"""Cross-state complete-Cell teacher forcing and checkpointed, native validation."""

import gzip
import hashlib
import json
import math
import os
import pickle
import random
import time
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path

import numpy as np
import torch

from cell_training_log import start_log
from int_parameters import digest
from partner_index_worlds import args
from relational_cell import RecipeGraph, RelationalCell
from relational_corpus import directory
from relational_native import measure


def setting(key, default):
    return int(os.environ.get("RC_" + key, default))


def atomic(path, value):
    tmp = path.with_suffix(".tmp")
    torch.save(value, tmp)
    tmp.replace(path)


class Data:
    def __init__(self, a, limit):
        p = directory(a)
        self.split = json.loads((p / "split.json").read_text())
        with gzip.open(p / "corpus.pkl.gz", "rb") as fp:
            cats, self.rows = pickle.load(fp)
        self.graphs = {}
        self.catalogs = cats
        groups = defaultdict(list)
        for idx, (_, cid, _, labels, family) in enumerate(self.rows["train"]):
            higher = any(len(cats[cid][1][t]) > 1 for t, _ in labels)
            group = (
                "higher"
                if higher
                else "binding"
                if family.startswith("binding")
                else "regular"
            )
            groups[group].append(idx)
        if not all(groups[k] for k in ("higher", "binding", "regular")):
            raise ValueError("missing required native training stratum")
        selector = random.Random(839)
        self.groups = {}
        for k, v in groups.items():
            v = v.copy()
            selector.shuffle(v)
            self.groups[k] = v
        if limit:
            if limit < 32:
                raise ValueError("state cap too small for three strata")
            higher = min(
                len(groups["higher"]),
                max(2, round(limit * len(groups["higher"]) / len(self.rows["train"]))),
            )
            binding = min(
                len(groups["binding"]),
                max(2, round(limit * len(groups["binding"]) / len(self.rows["train"]))),
            )
            for k, n in zip(
                ("higher", "binding", "regular"),
                (higher, binding, limit - higher - binding),
            ):
                self.groups[k] = self.groups[k][:n]
        self.ids = sorted(i for v in self.groups.values() for i in v)

    def graph(self, cid):
        if cid not in self.graphs:
            self.graphs[cid] = RecipeGraph(*self.catalogs[cid])
        return self.graphs[cid]

    def batch(self, rng, size):
        # Known positives select training examples only; online generation sees the entire menu.
        ids = []
        for k in ("higher", "binding"):
            v = self.groups[k]
            ids.extend(rng.sample(v, min(len(v), max(1, size // 8))))
        ids.extend(rng.sample(self.groups["regular"], size - len(ids)))
        rng.shuffle(ids)
        return ids


@torch.no_grad()
def validate(net, data, split):
    net.eval()
    sums = defaultdict(Counter)
    for key, cid, s, ts, src in data.rows[split]:
        g = data.graph(cid)
        lps = torch.cat(
            [net.complete([(g, s)], [ts[j : j + 64]])[0] for j in range(0, len(ts), 64)]
        )
        draws = net.complete([(g, s)], rng=np.random.default_rng(193), slots=32)
        got = set(draws)
        names = set(ts)
        families = {"all", src}
        for tag in families:
            c = sums[tag]
            c["states"] += 1
            c["ce"] += float(-lps.mean())
            c["entropy"] += math.log(len(ts))
            c["mass"] += float(lps.exp().sum())
            c["recall32"] += len(got & names) / len(ts)
            c["known_hit32"] += sum(t in names for t in draws) / 32
        for j, (tid, refs) in enumerate(ts):
            k = "higher" if len(g.layouts[tid]) > 1 else "primitive"
            for tag in (k, f"arity_{len(refs)}"):
                sums[tag]["targets"] += 1
                sums[tag]["target_nll"] -= float(lps[j])
                sums[tag]["target_found32"] += int(ts[j] in got)
    net.train()
    return {
        k: {
            m: (v if m in ("states", "targets") else v / (c["states"] or c["targets"]))
            for m, v in c.items()
        }
        for k, c in sums.items()
    }


def backward_batch(net, items, targets, objective, microbatch):
    """Accumulate the state-mean objective at fixed weights, including a partial last chunk."""
    n = len(items)
    total_ce = total_loss = forward_seconds = backward_seconds = 0.0
    for i in range(0, n, microbatch):
        start = time.perf_counter()
        lp = net.complete(items[i : i + microbatch], targets[i : i + microbatch])
        ce_sum = torch.stack([-v.mean() for v in lp]).sum()
        if objective == "ce":
            loss_sum = ce_sum
        else:
            loss_sum = torch.stack(
                [
                    torch.expm1(
                        16 * torch.log1p(-v.double().exp().clamp(max=1 - 1e-12))
                    ).mean()
                    for v in lp
                ]
            ).sum()
        loss = loss_sum / n
        forward_seconds += time.perf_counter() - start
        start = time.perf_counter()
        loss.backward()
        backward_seconds += time.perf_counter() - start
        total_ce += float(ce_sum.detach()) / n
        total_loss += float(loss.detach())
    return total_ce, total_loss, forward_seconds, backward_seconds


def run(a):
    torch.set_num_threads(setting("THREADS", 1))
    width, depth, seed = setting("WIDTH", 64), setting("DEPTH", 2), setting("SEED", 71)
    steps_budget, batch, limit = (
        setting("TOKENS", 500000),
        setting("BATCH", 16),
        setting("STATES", 0),
    )
    objective = os.environ.get("RC_OBJECTIVE", "ce")
    microbatch = setting("MICROBATCH", batch)
    if not 1 <= microbatch <= batch:
        raise ValueError("microbatch must be between one and the optimizer batch size")
    if objective not in ("ce", "set"):
        raise ValueError(objective)
    data = Data(a, limit)
    extra = setting("EXTRA_STATES", 0)
    if extra:
        from relational_prefix_data import attach

        attach(a, data, extra)
    cfg = dict(
        width=width,
        depth=depth,
        seed=seed,
        batch_states=batch,
        microbatch_states=microbatch,
        limit=limit,
        lr=0.001,
        clip=1,
        optimizer="AdamW",
        weight_decay=0.01,
        objective=objective,
        budget=steps_budget,
        data=digest(data.split),
        population=digest(data.ids),
        source_sha256={
            n: hashlib.sha256(Path(n).read_bytes()).hexdigest()
            for n in (
                "relational_train.py",
                "relational_cell.py",
                "relational_corpus.py",
                "relational_native.py",
            )
        },
    )
    name = f"relcell-d{width}-l{depth}-{objective}-b{batch}-s{seed}-n{limit or 'all'}-t{steps_budget}"
    if extra:
        name += f"-prefix{extra}"
    out = a.out / "continuation-exposure" / name
    out.mkdir(parents=True, exist_ok=True)
    if (out / "summary.json").exists():
        raise FileExistsError(out / "summary.json")
    torch.manual_seed(seed)
    rng = random.Random(839)
    net = RelationalCell(width, depth)
    count = sum(p.numel() for p in net.parameters())
    opt = torch.optim.AdamW(net.parameters(), lr=cfg["lr"])
    journal = start_log(out, f"seed{seed}", cfg, seed, cfg["data"], count)
    if journal is None:
        raise ValueError("SwanLab journal is required")
    (out / "config.json").write_text(json.dumps(cfg, indent=2))
    exposure = step = clipped = 0
    seen = set()
    names = set()
    connected = set()
    strata = Counter()
    elapsed = 0.0
    resume = out / "resume.pt"
    if resume.exists():
        snap = torch.load(resume, weights_only=False)
        if snap["cfg"] != cfg:
            raise ValueError("incompatible resume")
        net.load_state_dict(snap["model"])
        opt.load_state_dict(snap["opt"])
        rng.setstate(snap["rng"])
        exposure, step, clipped, seen, names, connected, elapsed, strata = snap[
            "progress"
        ]
    options = tuple(
        sorted((k, tuple(v) if isinstance(v, list) else v) for k, v in vars(a).items())
    )
    pool = ProcessPoolExecutor(max_workers=1, mp_context=get_context("spawn"))
    futures = []

    def record(results, ex):
        (out / f"native-{ex}.json").write_text(json.dumps(results))
        for r in results:
            if "native_failure" in r:
                journal.log(
                    {f"native_{r['cap']}/{r['case']}_g{r['seed']}_source_panic": 1}, ex
                )
                continue
            journal.log(
                {
                    f"native_{r['cap']}/{r['case']}_g{r['seed']}_{k}": r[k]
                    for k in ("coverage", "ept", "eps", "continuation_ept", "paid")
                    if r[k] is not None
                },
                ex,
            )

    def schedule(ex, weight):
        f = pool.submit(measure, options, weight)
        futures.append((ex, f))

        def done(future):
            try:
                record(future.result(), ex)
            except Exception as err:
                (out / f"native-error-{ex}.txt").write_text(repr(err))

        f.add_done_callback(done)

    for file in sorted(out.glob("weights-*.pt")):
        ex = int(file.stem.split("-")[-1])
        if ex <= exposure and not (out / f"native-{ex}.json").exists():
            schedule(ex, file)
    start = time.perf_counter()
    weight = out / f"weights-{exposure}.pt"
    while exposure < steps_budget:
        remaining = steps_budget - exposure
        ids = data.batch(rng, batch)
        items = []
        targets = []
        ent = []
        for i in ids:
            if not remaining:
                break
            _, cid, s, ts, src = data.rows["train"][i]
            g = data.graph(cid)
            labels = rng.sample(ts, min(32, len(ts), remaining))
            seen.add(i)
            names.update((i, t) for t in labels)
            for tid, refs in labels:
                strata["higher" if len(g.layouts[tid]) > 1 else "primitive"] += 1
                strata[f"arity_{len(refs)}"] += 1
            items.append((g, s))
            targets.append(labels)
            ent.append(math.log(len(ts)))
            remaining -= len(labels)
        opt.zero_grad(set_to_none=True)
        ce, loss, forward_seconds, backward_seconds = backward_batch(
            net, items, targets, objective, microbatch
        )
        clip_start = time.perf_counter()
        gn = float(
            torch.nn.utils.clip_grad_norm_(
                net.parameters(), cfg["clip"], error_if_nonfinite=True
            )
        )
        connected.update(k for k, p in net.named_parameters() if p.grad is not None)
        clipped += gn > cfg["clip"]
        t2 = time.perf_counter()
        opt.step()
        t3 = time.perf_counter()
        old = exposure
        exposure += sum(map(len, targets))
        step += 1
        duration = elapsed + t3 - start
        if step == 1 or exposure // 1000 != old // 1000 or exposure == steps_budget:
            h = float(np.mean(ent))
            journal.log(
                {
                    "train/ce": ce,
                    "train/h": h,
                    "train/ce_minus_h": ce - h,
                    "train/objective": loss,
                    "train/states": len(seen),
                    "train/targets": len(names),
                    "train/batch_states": len(items),
                    "train/microbatch_states": min(len(items), microbatch),
                    "train/microbatches": math.ceil(len(items) / microbatch),
                    "train/batch_tokens": exposure - old,
                    "train/lr": cfg["lr"],
                    "train/grad_norm_preclip": gn,
                    "train/clipped_fraction": clipped / step,
                    "train/steps": step,
                    "train/tokens": exposure,
                    "train/seconds": duration,
                    "train/tokens_per_s": exposure / duration,
                    "parameters/total": count,
                    "parameters/backward": sum(
                        p.numel() for k, p in net.named_parameters() if k in connected
                    ),
                    "parameters/forward_lower_bound": sum(
                        p.numel() for k, p in net.named_parameters() if k in connected
                    ),
                    "sample/forward_host_s": forward_seconds,
                    "sample/backward_host_s": backward_seconds + t2 - clip_start,
                    "sample/optimizer_host_s": t3 - t2,
                },
                exposure,
            )
        if exposure // 10000 != old // 10000 or exposure == steps_budget:
            weight = out / f"weights-{exposure}.pt"
            atomic(weight, dict(width=width, depth=depth, model=net.state_dict()))
            atomic(
                resume,
                dict(
                    cfg=cfg,
                    model=net.state_dict(),
                    opt=opt.state_dict(),
                    rng=rng.getstate(),
                    progress=(
                        exposure,
                        step,
                        clipped,
                        seen,
                        names,
                        connected,
                        duration,
                        strata,
                    ),
                ),
            )
            schedule(exposure, weight)
            if exposure // 100000 != old // 100000 or exposure == steps_budget:
                vs = validate(net, data, "validation")
                journal.log(
                    {f"validation/{k}": v for k, v in vs["all"].items()}, exposure
                )
                (out / f"validation-{exposure}.json").write_text(json.dumps(vs))
    trained_seconds = elapsed + time.perf_counter() - start
    transfer = validate(net, data, "binding_test")
    (out / "binding-test.json").write_text(json.dumps(transfer))
    pool.shutdown()
    for _, f in futures:
        f.result()
    final = measure(
        options,
        weight,
        ("fact", "loopfact", "sum-divisors", "shared-polynomial", "crossed-difference"),
        (16, 32, 64, 128, 256, None),
    )
    (out / "native-final.json").write_text(json.dumps(final))
    (out / "summary.json").write_text(
        json.dumps(
            dict(
                parameters=count,
                connected=sum(
                    p.numel() for k, p in net.named_parameters() if k in connected
                ),
                exposures=exposure,
                states=len(seen),
                targets=len(names),
                steps=step,
                seconds=trained_seconds,
                tokens_s=exposure / trained_seconds,
                strata=strata,
                clipped=clipped,
            )
        )
    )
    journal.finish()


if __name__ == "__main__":
    run(args())
