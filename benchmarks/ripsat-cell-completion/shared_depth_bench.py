"""Measure one-window native replay under equal paid, matmul and wall budgets."""

import argparse
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import random
import time

import torch
from native_receiver import receiver
from repeat_sampling import issue
from train_one_round import Pointer, encode, tensor_rows


@torch.inference_mode()
def audit(model, entries, sizes):
    counts = Counter()
    for e in entries:
        f = e["frame"]
        rows, refs = encode(f)
        x = tensor_rows([rows])
        h, k, m, p, r = model.memory(x)
        first = model.first(p + model.role.weight[0]).tanh()
        old = model.pointer(first, k, m)
        history = [dict(rule=0, token=1, parents=refs[:1])] * 2
        changed = dict(f, accepted=history, run=f["run"] + 1)
        # No change to published ports. In the legacy encoder neither injected field is read.
        new_x = tensor_rows([encode(changed)[0]])
        h2, k2, m2, p2, r2 = model.memory(new_x)
        new = model.pointer(model.first(p2 + model.role.weight[0]).tanh(), k2, m2)
        if not all(
            torch.equal(i, j)
            for i, j in [(x, new_x), (h, h2), (r, r2), (k, k2), (p, p2), (old, new)]
        ):
            raise ValueError("history reaches legacy decoder")
        if not counts:
            req, _ = issue(model, f, sizes, 1, "wor", "paid", 8, 193)
            retry, _ = issue(model, changed, sizes, 1, "wor", "paid", 8, 193)
            if [(t["rule"], t["parents"]) for t in req] != [
                (t["rule"], t["parents"]) for t in retry
            ]:
                raise ValueError("exclusion set incorrectly retained across views")
        counts["identical_states"] += 1
    return counts


def main():
    a = argparse.ArgumentParser()
    for k in ("root", "corpus", "original", "worker"):
        a.add_argument(k, type=Path)
    a.add_argument("--short-curves", action="store_true")
    a.add_argument("--fixed-draws", action="store_true")
    args = a.parse_args()
    suffix = "-draws" if args.fixed_draws else "-short" if args.short_curves else ""
    root = args.root
    torch.set_num_threads(2)
    entries = json.loads((root / "public.json").read_text())
    ir = args.corpus / "recipe/program.json"
    core = json.loads(ir.read_bytes())["source_core"]
    sizes = [len(rule["body"]) for rule in core["rulesets"][0]["rules"]]
    models = {}
    for name, path in [
        ("original", args.original),
        ("mixed71", root / "mixed-71/weights.pt"),
        ("mixed113", root / "mixed-113/weights.pt"),
    ]:
        net = Pointer(len(core["tables"]), len(sizes))
        net.load_state_dict(torch.load(path, weights_only=True))
        net.eval()
        models[name] = net
    (root / "audit.json").write_text(
        json.dumps(audit(models["original"], entries, sizes)) + "\n"
    )
    graphs = {}
    with (
        receiver(args.worker, ir) as (run, _),
        gzip.open(root / f"cases{suffix}.jsonl.gz", "wt") as out,
    ):
        # Warm inference and transport; results discarded before the timed suites.
        for d in (1, 2, 4, 8):
            entry = entries[0]
            for sampling in ("iid", "wor"):
                req, _ = issue(
                    models["mixed71"], entry["frame"], sizes, d, sampling, "paid", 32, 5
                )
                run(entry["initial"], req)
        for condition in (
            ("draw32", "draw32wall")
            if args.fixed_draws
            else ("paid8", "paid16")
            if args.short_curves
            else ("paid", "compute", "wall")
        ):
            budget = {"paid8": 8, "paid16": 16}.get(condition, 32)
            for trial in range(3 if condition.endswith("wall") else 1):
                for seed in (193, 307):
                    group = list(enumerate(entries))
                    random.Random(8309 + trial + seed).shuffle(group)
                    arms = [
                        (name, d, policy)
                        for name in models
                        for d in ((1,) if name == "original" else (1, 2, 4, 8))
                        for policy in ("iid", "wor")
                    ]
                    random.Random(seed + trial).shuffle(arms)
                    for name, d, policy in arms:
                        results = []
                        start = time.perf_counter()
                        # Deadline covers a stream of equally ordered native entries. In-flight
                        # calls must finish and are charged, even when the response arrives late.
                        deadline = 0.200 if condition.endswith("wall") else float("inf")
                        for idx, e in group:
                            if time.perf_counter() - start >= deadline:
                                break
                            req, work = issue(
                                models[name],
                                e["frame"],
                                sizes,
                                d,
                                policy,
                                condition,
                                budget,
                                seed * 1000 + idx,
                            )
                            generation_done = time.perf_counter()
                            q = run(e["initial"], req)
                            end = time.perf_counter()
                            results.append(
                                (
                                    e["uid"],
                                    req,
                                    work,
                                    q,
                                    end - start,
                                    end - generation_done,
                                )
                            )
                        elapsed = time.perf_counter() - start
                        case = dict(
                            condition=condition,
                            trial=trial,
                            seed=seed,
                            model=name,
                            depth=d,
                            policy=policy,
                            elapsed=elapsed,
                        )
                        rows = []
                        for uid, req, work, q, t, native_s in results:
                            raw = json.dumps(q["final"], separators=(",", ":"))
                            key = hashlib.sha256(raw.encode()).hexdigest()
                            graphs[key] = q["final"]
                            rows.append(
                                dict(
                                    uid=uid,
                                    work=work,
                                    final=key,
                                    ready_s=t,
                                    native_s=native_s,
                                    on_time=t <= deadline,
                                    credit=q["credit"]["origins"],
                                    counts=q["counts"],
                                    unused=q["unused"],
                                    requests=[
                                        [
                                            x["rule"],
                                            [
                                                (
                                                    p["address"]["token"],
                                                    p["address"]["op"],
                                                    p["version"],
                                                )
                                                for p in x["parents"]
                                            ],
                                        ]
                                        for x in req
                                    ],
                                )
                            )
                        out.write(
                            json.dumps(dict(**case, rows=rows), separators=(",", ":"))
                            + "\n"
                        )
                print(condition, trial, flush=True)
    with gzip.open(root / f"graphs{suffix}.json.gz", "wt") as out:
        json.dump(graphs, out, separators=(",", ":"))


if __name__ == "__main__":
    main()
