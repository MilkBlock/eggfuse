"""Time one real teacher-forced training microbatch on CPU and Metal with identical weights."""

import copy
import json
import os
import random
import time
from contextlib import nullcontext
from unittest.mock import patch

import torch

import relational_cell
from partner_index_worlds import args
from relational_corpus import directory
from relational_train import Data


def device_graph(g, device):
    result = copy.copy(g)
    for key, value in vars(g).items():
        if isinstance(value, torch.Tensor):
            setattr(result, key, value.to(device))
    return result


def synchronization(device):
    if device == "mps":
        torch.mps.synchronize()


def step(device, model, items, labels, original_bits, initial, microbatch=None):
    model.load_state_dict(initial)
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.001, weight_decay=0.01)
    optimizer.zero_grad(set_to_none=True)
    synchronization(device)
    start = time.perf_counter()
    context = torch.device(device) if device == "mps" else nullcontext()
    # The public field observer supplies uint64 words on the host. Neural FP32
    # features and graph operands must reside on the same device as the readout.
    with (
        context,
        patch.object(relational_cell, "bits", lambda x: original_bits(x).to(device)),
    ):
        n = len(items)
        chunk = microbatch or n
        ce = 0.0
        for i in range(0, n, chunk):
            lp = model.complete(items[i : i + chunk], labels[i : i + chunk])
            loss = torch.stack([-v.mean() for v in lp]).sum() / n
            loss.backward()
            ce += float(loss.detach().cpu())
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1, error_if_nonfinite=True)
        optimizer.step()
        synchronization(device)
        seconds = time.perf_counter() - start
    grads = torch.cat(
        [
            p.grad.detach().cpu().flatten()
            for p in model.parameters()
            if p.grad is not None
        ]
    )
    return dict(seconds=seconds, ce=ce), grads


def fresh_batches(a, data, rng, width, repeats):
    torch.manual_seed(71)
    cpu = relational_cell.RelationalCell(width, 2)
    models = {"cpu": cpu, "mps": copy.deepcopy(cpu).to("mps")}
    initial = {d: copy.deepcopy(m.state_dict()) for d, m in models.items()}
    orig = relational_cell.bits
    cached = {}
    dest = directory(a) / f"device-probe-w{width}-fresh256.json"
    result = dict(
        width=width,
        states=256,
        microbatch=32,
        torch=torch.__version__,
        parameters=sum(p.numel() for p in cpu.parameters()),
        rows=[],
    )
    for idx in range(repeats):
        start = time.perf_counter()
        items, labels = [], []
        for i in data.batch(rng, 256):
            _, cid, s, ts, _ = data.rows["train"][i]
            items.append((data.graph(cid), s))
            labels.append(rng.sample(ts, min(32, len(ts))))
        host = time.perf_counter() - start
        start = time.perf_counter()
        for g, _ in items:
            if g not in cached:
                cached[g] = device_graph(g, "mps")
        synchronization("mps")
        staging = time.perf_counter() - start
        samples = {"cpu": items, "mps": [(cached[g], s) for g, s in items]}
        grads, pair = {}, {}
        for d in ("cpu", "mps") if idx % 2 == 0 else ("mps", "cpu"):
            row, grads[d] = step(d, models[d], samples[d], labels, orig, initial[d], 32)
            row.update(
                device=d,
                batch=idx,
                targets=sum(map(len, labels)),
                host_pack_seconds=host,
                static_transfer_seconds=staging if d == "mps" else 0,
            )
            row["all_seconds"] = row["seconds"] + host + row["static_transfer_seconds"]
            pair[d] = row
        err = float((grads["cpu"] - grads["mps"]).norm() / grads["cpu"].norm())
        gap = abs(pair["cpu"]["ce"] - pair["mps"]["ce"])
        result["rows"].append(
            dict(
                cpu=pair["cpu"],
                mps=pair["mps"],
                relative_gradient_error=err,
                ce_gap=gap,
            )
        )
        dest.write_text(json.dumps(result, indent=2))
        print(result["rows"][-1], flush=True)
        if err > 2e-3 or gap > 2e-4:
            raise ValueError(
                "variable-shape CPU/Metal gradient or CE outside tolerance"
            )


def probe(a):
    if (
        os.environ.get("PYTORCH_ENABLE_MPS_FALLBACK") == "1"
        or not torch.backends.mps.is_available()
    ):
        raise ValueError("comparison requires Metal and disabled CPU fallback")
    torch.set_num_threads(4)
    data = Data(a, 0)
    rng = random.Random(839)
    width = int(os.getenv("RC_WIDTH", "216"))
    repeats = int(os.getenv("RC_FRESH_BATCHES", "0"))
    if repeats:
        return fresh_batches(a, data, rng, width, repeats)
    ids = data.batch(rng, 256)
    size = int(os.getenv("RC_PROBE_STATES", "32"))
    items = []
    labels = []
    for i in ids[:size]:
        _, cid, s, ts, _ = data.rows["train"][i]
        items.append((data.graph(cid), s))
        labels.append(rng.sample(ts, min(32, len(ts))))
    torch.manual_seed(71)
    cpu = relational_cell.RelationalCell(width, 2)
    gpu = copy.deepcopy(cpu).to("mps")
    models = {"cpu": cpu, "mps": gpu}
    original_bits = relational_cell.bits
    initial = {d: copy.deepcopy(n.state_dict()) for d, n in models.items()}
    graphs = {g: device_graph(g, "mps") for g, s in items}
    samples = {"cpu": items, "mps": [(graphs[g], s) for g, s in items]}
    dest = directory(a) / f"device-probe-w{width}-n{size}.json"
    result = dict(
        width=width,
        states=size,
        targets=sum(map(len, labels)),
        torch=torch.__version__,
        parameters=sum(p.numel() for p in cpu.parameters()),
        training_artifacts_updated=False,
        rows=[],
    )
    dest.write_text(json.dumps(result))
    ref = None
    for idx, d in enumerate(
        ("cpu", "mps", "cpu", "mps", "mps", "cpu", "cpu", "mps", "mps", "cpu")
    ):
        row, grad = step(d, models[d], samples[d], labels, original_bits, initial[d])
        if ref is None:
            ref = grad
        row.update(
            device=d,
            warmup=idx < 2,
            relative_gradient_error=float((grad - ref).norm() / ref.norm()),
        )
        result["rows"].append(row)
        dest.write_text(json.dumps(result, indent=2))
        print(row, flush=True)
        if (
            abs(row["ce"] - result["rows"][0]["ce"]) > 2e-4
            or row["relative_gradient_error"] > 2e-3
        ):
            raise ValueError(
                "complete token CE or clipped gradient outside FP32 comparison tolerance"
            )


if __name__ == "__main__":
    probe(args())
