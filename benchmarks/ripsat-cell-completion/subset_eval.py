"""Generate from public frames only. All reference comparisons live in offline scorers."""

import argparse
import gzip
import hashlib
import json
import random
import time
from collections import Counter
from pathlib import Path

import numpy as np
import torch

from native_receiver import receiver
from repeat_sampling import finish_without_replacement
from subset_model import SubsetPointer, load_examples
from train_one_round import encode, tensor_rows


def draw(model, mem, arities, count, gen):
    h, k, v, p, rlog = mem
    r = torch.multinomial(rlog[0].softmax(0), count, True, generator=gen)
    q = model.first(p + model.role(r)).tanh()
    a = torch.multinomial(
        model.pointer(q, k, v).softmax(-1), 1, generator=gen
    ).flatten()
    b = torch.full_like(a, -1)
    two = arities[r] == 2
    if two.any():
        q2 = model.next(torch.cat((q[two], h[0, a[two]]), -1)).tanh()
        b[two] = torch.multinomial(
            model.pointer(q2, k, v).softmax(-1), 1, generator=gen
        ).flatten()
    return list(zip(r.tolist(), a.tolist(), b.tolist()))


def propose(model, frame, sizes, mode, sampler, budget, seed, chunk=4):
    rows, refs = encode(frame)
    if len(set(refs)) != len(refs):
        raise ValueError("nonunique named/versioned row")
    base = model.memory(tensor_rows([rows]))
    rng = torch.Generator().manual_seed(seed)
    nrng = np.random.default_rng(seed)
    arities = torch.tensor(sizes)
    history, signed, trace = {}, [], []
    for start in range(0, budget, chunk):
        mem = (
            model.read_draft(base, [list(history)])
            if mode in ("subset", "ul")
            else base
        )
        draws = draw(model, mem, arities, min(budget - start, chunk), rng)
        raw = draws.copy()
        prior = list(history)
        new = [d for d in dict.fromkeys(draws) if d not in history]
        issued = draws if sampler == "iid" else new
        if sampler == "paid" and len(new) < len(draws):
            extra, _ = finish_without_replacement(
                model, mem, sizes, prior + new, len(prior) + len(draws), nrng
            )
            issued = new + extra
        history.update(dict.fromkeys(issued))
        trace.append({"raw": raw, "issued": issued})
        signed.extend(issued)
    req = []
    for i, (r, a, b) in enumerate(signed, 1):
        parents = []
        for j in (a,) if b < 0 else (a, b):
            owner, op, version = refs[j]
            parents.append({"address": {"token": owner, "op": op}, "version": version})
        req.append({"rule": r, "parents": parents, "token": i, "run": frame["run"]})
    return req, trace


@torch.inference_mode()
def probe(model, data, mode):
    metrics = Counter()
    for uid, rows, targets in data:
        if not targets:
            continue
        base = model.memory(tensor_rows([rows]))
        rng = random.Random(uid)
        y = targets.copy()
        rng.shuffle(y)

        def lp(hist, base=base, y=y):
            mem = model.read_draft(base, [hist]) if mode in ("subset", "ul") else base
            return model.log_joint(mem, torch.tensor([(0, *t) for t in y])).exp()

        orig = lp([])
        metrics.update(states=1, valid_mass=float(orig.sum()))
        if len(y) < 2:
            continue
        k = max(1, len(y) // 2)
        cond = lp(y[:k])
        metrics.update(
            paired=1,
            used_before=float(orig[:k].sum()),
            used_after=float(cond[:k].sum()),
            remaining_before=float(orig[k:].sum()),
            remaining_after=float(cond[k:].sum()),
            mass_exhausted=float(lp(y).sum()),
        )
        candidate = next((j for j in range(1, len(y)) if y[j][0] == y[0][0]), None)
        if candidate is not None:
            a, b = lp([y[0]]), lp([y[candidate]])
            metrics.update(
                swaps=1, correct_flip=int(a[candidate] > a[0] and b[candidate] < b[0])
            )
    return dict(metrics)


@torch.inference_mode()
def main():
    p = argparse.ArgumentParser()
    for key in ("corpus", "root", "public", "worker", "baseline"):
        p.add_argument(key, type=Path)
    p.add_argument("--models", nargs="+", required=True)
    p.add_argument("--probe-only", choices=("validation", "test"))
    p.add_argument("--trials", type=int, default=2)
    p.add_argument("--chunk", type=int, default=4)
    args = p.parse_args()
    torch.set_num_threads(1)
    core = json.loads((args.corpus / "recipe/program.json").read_bytes())["source_core"]
    sizes = [len(r["body"]) for r in core["rulesets"][0]["rules"]]
    models = {}
    modes = {}
    for tag in args.models:
        model = SubsetPointer(len(core["tables"]), len(sizes)).eval()
        directory = args.baseline if tag == "original" else args.root / tag
        model.load_state_dict(torch.load(directory / "weights.pt", weights_only=True))
        models[tag] = model
        modes[tag] = tag.split("-")[0]
    if args.probe_only:
        data = load_examples(args.root / f"{args.probe_only}.jsonl.gz")
        for tag, model in models.items():
            stats = probe(model, data, modes[tag])
            print(tag, stats)
            (args.root / f"probe-{args.probe_only}-{tag}.json").write_text(
                json.dumps(stats, indent=2)
            )
        return
    entries = json.loads(args.public.read_bytes())
    graphs = {}
    jobs = [
        (tag, seed, sampler, budget)
        for tag in models
        for seed in (193, 307)
        for sampler in ("iid", "unique", "paid")
        for budget in (4, 8, 16, 32)
    ]
    prefix = f"k{args.chunk}-" + "-".join(args.models)
    with (
        receiver(args.worker, args.corpus / "recipe/program.json") as (run, _),
        gzip.open(args.root / f"native-{prefix}.jsonl.gz", "wt") as stream,
    ):
        for trial in range(args.trials):
            random.Random(trial).shuffle(jobs)
            for tag, seed, sampler, budget in jobs:
                model = models[tag]
                for e in entries:
                    t = time.perf_counter()
                    req, trace = propose(
                        model,
                        e["frame"],
                        sizes,
                        modes[tag],
                        sampler,
                        budget,
                        seed + int(e["uid"][:8], 16),
                        args.chunk,
                    )
                    g = time.perf_counter()
                    q = run(e["initial"], req)
                    end = time.perf_counter()
                    if q["unused"]:
                        raise ValueError("request not consumed")
                    raw = json.dumps(q["final"], sort_keys=True)
                    sig = hashlib.sha256(raw.encode()).hexdigest()
                    graphs[sig] = q["final"]
                    print(
                        json.dumps(
                            {
                                "tag": tag,
                                "seed": seed,
                                "budget": budget,
                                "sampler": sampler,
                                "trial": trial,
                                "uid": e["uid"],
                                "chunk": args.chunk,
                                "trace": trace,
                                "paid": len(req),
                                "final": sig,
                                "credit": q["credit"]["origins"],
                                "counts": q["counts"],
                                "generation_s": g - t,
                                "elapsed": end - t,
                            }
                        ),
                        file=stream,
                    )
    with gzip.open(args.root / f"endpoints-{prefix}.json.gz", "wt") as out:
        json.dump(graphs, out)


if __name__ == "__main__":
    main()
