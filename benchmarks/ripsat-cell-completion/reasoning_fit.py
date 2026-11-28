"""Full-width calculus scaling on nested, independently certified native worlds."""

import argparse
import gzip
import json
import os
import random
import subprocess
import sys
import time
from pathlib import Path

# Foundation selects its compiler temp directory when torch is imported.
if (
    __name__ == "__main__"
    and sys.platform == "darwin"
    and "mps" in sys.argv
    and "TMPDIR" in os.environ
):
    from reasoning_device_tmp import redirect_metal_tmp

    redirect_metal_tmp()

import numpy as np
import torch

from calculus_model import CalculusPointer

SHAPES = {"20k": (32, 1, 4), "100k": (64, 2, 4), "1m": (192, 3, 6), "10m": (512, 4, 8)}


def load(root, split, limit, shallow=False):
    data = []
    worlds = 0
    for path in sorted((root / "data").glob(f"{split}-*.jsonl.gz")):
        with gzip.open(path, "rt") as f:
            for line in f:
                w = json.loads(line)
                if shallow and (w["depth"] is None or w["depth"] > 3):
                    continue
                worlds += 1
                for x, y, end in w["states"]:
                    data.append(
                        (np.array(x, dtype=np.int16), tuple(map(tuple, y)), end)
                    )
                if worlds == limit:
                    return data
    if worlds < limit:
        raise ValueError(f"insufficient worlds: {worlds}/{limit}")
    return data


def prepare(data, indices, rng, history_enabled=True):
    n = max(len(data[i][0]) for i in indices)
    x = np.zeros((len(indices), n, 4), dtype=np.int32)
    history = []
    labels = []
    ends = []
    keys = []
    for i, idx in enumerate(indices):
        rows, ys, end = data[idx]
        x[i, : len(rows)] = rows
        if end:
            ends.append(i)
            continue
        ordered = list(enumerate(ys))
        rng.shuffle(ordered)
        k = rng.randrange(len(ys)) if history_enabled else 0
        history.extend((i, *v) for _, v in ordered[:k])
        for ordinal, v in ordered[k:]:
            labels.append((i, *v, len(ys) - k))
            keys.append((idx, ordinal))
    return x, history, labels, ends, keys


def loss_for(model, packed, device):
    x, hist, labels, ends, _ = packed

    def ix(a):
        return torch.as_tensor(a, dtype=torch.long, device=device)

    h, k, m, p, logits = model.memory(ix(x))
    if hist:
        # Run the shared draft read only on states with pending named requests.
        idx = sorted({v[0] for v in hist})
        local = {v: i for i, v in enumerate(idx)}
        hh = [[] for _ in idx]
        for i, r, a, b in hist:
            hh[local[i]].append((r, a, b))
        sub = ix(idx)
        revised = model.read_draft(tuple(v[sub] for v in (h, k, m, p, logits)), hh)
        rh, rk, _, rp, rl = revised
        rl = torch.cat([rl[:, :-1], torch.full_like(rl[:, -1:], -torch.inf)], -1)
        h, k, p, logits = (
            v.index_copy(0, sub, z) for v, z in zip((h, k, p, logits), (rh, rk, rp, rl))
        )
    total = logits.new_zeros(())
    if labels:
        i, r, a, b, den = ix(labels).T
        q = model.first(p[i] + model.role(r)).tanh()
        second = model.next(torch.cat([q, h[i, a]], -1)).tanh()
        lp = (
            logits.log_softmax(-1)[i, r]
            + model.pointer(q, k[i], m[i])
            .log_softmax(-1)
            .gather(1, a[:, None])
            .flatten()
        )
        lp = (
            lp
            + model.pointer(second, k[i], m[i])
            .log_softmax(-1)
            .gather(1, b[:, None])
            .flatten()
        )
        total = -(lp / den).sum()
    if ends:
        total = total - logits[ix(ends)].log_softmax(-1)[:, -1].sum()
    return total / len(x)


def fit(a):
    w, layers, heads = SHAPES[a.size]
    name = f"{a.size}-u{a.worlds}{'-historical' if a.historical else ''}{'-shallow' if a.shallow else ''}-s{a.seed}"
    out = a.root / name
    out.mkdir(exist_ok=False)
    torch.manual_seed(a.seed)
    torch.set_num_threads(3)
    rng = random.Random(a.seed)
    program = json.loads((a.root / "data/program.json").read_bytes())["source_core"]
    m = CalculusPointer(
        len(program["tables"]), 8, not a.historical, width=w, layers=layers, heads=heads
    ).to(a.device)
    opt = torch.optim.AdamW(m.parameters(), lr=0.0005)
    total = sum(p.numel() for p in m.parameters())
    weights = out / "weights.pt"
    conf = {
        "model": name,
        "registered": total,
        "pid": os.getpid(),
        "git": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
        "data_version": a.root.name,
        "training_seed": a.seed,
        "checkpoint": str(weights),
        "width": w,
        "layers": layers,
        "heads": heads,
        "ffn": 2 * w,
        "batch_states": a.batch,
        "device": a.device,
        "objective": "full Cell or verified END CE",
        "lr": 0.0005,
        "worlds": a.worlds,
        "shallow": a.shallow,
        "use_end": not a.historical,
        "exposure_goal": a.exposure,
    }
    (out / "config.json").write_text(json.dumps(conf, indent=2))
    with (out / "live.jsonl").open("w", buffering=1) as j:

        def log(x):
            print(json.dumps(x), file=j, flush=True)

        log(dict(kind="config", **conf))
        tracker = subprocess.Popen(
            [
                Path.home() / ".local/share/cell-tracking/venv/bin/python",
                a.swan,
                "journal",
                "--path",
                out / "live.jsonl",
                "--logdir",
                os.environ["CELL_SWANLOG"],
            ]
        )
        data = load(a.root, "train", a.worlds, a.shallow)
        val = load(a.root, "validation", 64)
        if a.historical:
            data = [row for row in data if row[1]]
            val = [row for row in val if row[1]]
        vr = random.Random(433)
        vb = [
            prepare(
                val, list(range(i, min(len(val), i + a.batch))), vr, not a.historical
            )
            for i in range(0, len(val), a.batch)
        ]
        seen = set()
        seen_targets = set()
        n = steps = ne = 0
        ce = ns = fw = bw = op = 0
        start = time.perf_counter()

        def sync():
            if a.device == "mps":
                torch.mps.synchronize()

        while n < a.exposure:
            order = list(range(len(data)))
            rng.shuffle(order)
            for start_i in range(0, len(order), a.batch * 12):
                group = sorted(
                    order[start_i : start_i + 12 * a.batch],
                    key=lambda i: len(data[i][0]),
                )
                batches = [
                    group[i : i + a.batch] for i in range(0, len(group), a.batch)
                ]
                rng.shuffle(batches)
                for indices in batches:
                    packed = prepare(data, indices, rng, not a.historical)
                    t = time.perf_counter()
                    opt.zero_grad(set_to_none=True)
                    loss = loss_for(m, packed, a.device)
                    sync()
                    fw += time.perf_counter() - t
                    t = time.perf_counter()
                    loss.backward()
                    norm = torch.nn.utils.clip_grad_norm_(m.parameters(), 1.0)
                    sync()
                    bw += time.perf_counter() - t
                    t = time.perf_counter()
                    opt.step()
                    sync()
                    op += time.perf_counter() - t
                    ce += float(loss.detach()) * len(indices)
                    ns += len(indices)
                    prev = n
                    n += len(packed[-1])
                    ne += len(packed[3])
                    steps += 1
                    seen.update(indices)
                    seen_targets.update(packed[-1])
                    if not np.isfinite(ce):
                        raise ArithmeticError("nonfinite CE")
                    if prev // 10000 != n // 10000 or steps == 1 or n >= a.exposure:
                        with torch.no_grad():
                            v = sum(
                                float(loss_for(m, b, a.device)) * len(b[0]) for b in vb
                            ) / len(val)
                        elapsed = time.perf_counter() - start
                        con = sum(
                            p.numel() for p in m.parameters() if p.grad is not None
                        )
                        metrics = {
                            "train_ce": ce / ns,
                            "validation_ce": v,
                            "exposures": n,
                            "end_exposures": ne,
                            "optimizer_steps": steps,
                            "training_states": len(seen),
                            "unique_full_targets": len(seen_targets),
                            "parameters_connected": con,
                            "parameters_forward": con,
                            "gradient_norm": float(norm),
                            "lr": 0.0005,
                            "training_seconds": elapsed,
                            "tokens_per_second": n / elapsed,
                            "forward_seconds": fw,
                            "backward_seconds": bw,
                            "optimizer_seconds": op,
                        }
                        log({"kind": "metrics", "step": n, "metrics": metrics})
                        ce = ns = 0
                        if prev // 100000 != n // 100000 or n >= a.exposure:
                            torch.save(m.state_dict(), weights)
                    if n >= a.exposure:
                        break
                if n >= a.exposure:
                    break
        (out / "training.json").write_text(
            json.dumps(
                dict(
                    parameters=total,
                    available_states=len(data),
                    available_targets=sum(len(y) for _, y, _ in data),
                    **metrics,
                ),
                indent=2,
            )
        )
        log({"kind": "finish"})
        if tracker.wait(timeout=120):
            raise RuntimeError("SwanLab failed")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    p.add_argument("swan", type=Path)
    p.add_argument("size", choices=list(SHAPES))
    p.add_argument("worlds", type=int)
    p.add_argument("--shallow", action="store_true")
    p.add_argument("--historical", action="store_true")
    p.add_argument("--seed", type=int, default=71)
    p.add_argument("--device", choices=["cpu", "mps"], default="cpu")
    p.add_argument("--batch", type=int, default=128)
    p.add_argument("--exposure", type=int, default=500000)
    fit(p.parse_args())
