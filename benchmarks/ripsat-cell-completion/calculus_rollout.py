"""Named-only native replay bridge. Neural decisions receive only the current public view."""

import argparse
import gzip
import json
import random
import time
from pathlib import Path

import numpy as np
import torch

from calculus_model import CalculusPointer
from calculus_public import public_frames
from native_receiver import receiver
from repeat_sampling import finish_without_replacement
from subset_eval import draw
from train_one_round import encode, tensor_rows


def page(model, frame, policy, capacity, generator, stop_rng, rng, offset):
    if policy == "factorized-random":
        refs = [(a["token"], a["op"], v["version"]) for a, v in frame["updates"]]
        rules = torch.randint(
            model.role.num_embeddings, (capacity,), generator=generator
        )
        parents = torch.randint(len(refs), (capacity, 2), generator=generator)
        proposals = [tuple(t) for t in torch.cat((rules[:, None], parents), 1).tolist()]
        history = dict.fromkeys(proposals)
        end_p = None
    else:
        rows, refs = encode(frame)
        base = model.memory(tensor_rows([rows]))
        end_p = base[-1][0].softmax(0)[-1].item() if model.use_end else None
        # At a fresh publication: one categorical END/continue decision.
        # Conditional on continue, sample from the exact remaining Rule marginal.
        if policy == "autonomous" and torch.rand((), generator=stop_rng).item() < end_p:
            return [], [], True, end_p
        history = {}
        proposals = []
        sizes = [2] * model.role.num_embeddings
        chunk = 4 if model.use_end else capacity
        for start in range(0, capacity, chunk):
            mem = model.read_draft(base, [list(history)]) if model.use_end else base
            mem = (*mem[:-1], mem[-1][:, : len(sizes)])
            raw = draw(
                model, mem, torch.tensor(sizes), min(chunk, capacity - start), generator
            )
            proposals.extend(raw)
            history.update(dict.fromkeys(raw))
        if policy == "historical-wor":
            extra, _ = finish_without_replacement(
                model, mem, sizes, list(history), capacity, rng
            )
            history.update(dict.fromkeys(extra))
    signed = []
    for i, (rule, a, b) in enumerate(history, 1):
        parents = [
            {"address": {"token": o, "op": p}, "version": v}
            for o, p, v in (refs[a], refs[b])
        ]
        signed.append(
            {"token": offset + i, "rule": rule, "parents": parents, "run": frame["run"]}
        )
    return signed, proposals, False, end_p


def rollout(model, init, run, frames, policy, budget, seed, window_capacity=8):
    generator = torch.Generator().manual_seed(seed)
    stop_rng = torch.Generator().manual_seed(seed + 1000003)
    rng = np.random.default_rng(seed)
    tape = []
    record = []
    start = time.perf_counter()
    state = run(init, [], through=0)
    deltas = [json.loads(l) for l in frames.read_text().splitlines()]
    run_id = 1
    while len(tape) < budget:
        if not deltas or deltas[-1]["run"] < run_id:
            reason = "source_schedule"
            break
        current = list(public_frames(deltas[:run_id]))[-1]
        if current["run"] != run_id:
            raise ValueError("noncontiguous publication")
        req, raw, end, prob = page(
            model,
            current,
            policy,
            min(window_capacity, budget - len(tape)),
            generator,
            stop_rng,
            rng,
            len(tape),
        )
        record.append(
            {
                "run": run_id,
                "raw": raw,
                "paid": len(req),
                "end": end,
                "end_probability": prob,
                "before": state["final"],
            }
        )
        if end:
            reason = "model_end"
            break
        if not req:
            raise ValueError("unexpected empty batch")
        tape.extend(req)
        state = run(init, tape, through=run_id)
        if state["unused"]:
            raise ValueError("source window closed before issue")
        deltas = [json.loads(l) for l in frames.read_text().splitlines()]
        run_id += 1
    else:
        reason = "paid_cap"
    elapsed = time.perf_counter() - start
    return {
        "reason": reason,
        "windows": record,
        "tape": tape,
        "counts": state["counts"],
        "credit": state["credit"],
        "final": state["final"],
        "seconds": elapsed,
    }


@torch.inference_mode()
def main():
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    p.add_argument("worker", type=Path)
    p.add_argument("--models", nargs="+", required=True)
    p.add_argument("--budgets", nargs="+", type=int, default=[16, 32, 64])
    p.add_argument("--trials", type=int, default=2)
    a = p.parse_args()
    torch.set_num_threads(1)
    c = json.loads((a.root / "program.json").read_text())["source_core"]
    models = {}
    for name in a.models:
        m = CalculusPointer(
            len(c["tables"]), len(c["rulesets"][0]["rules"]), name.startswith("subset")
        ).eval()
        m.load_state_dict(torch.load(a.root / name / "weights.pt", weights_only=True))
        models[name] = m
    # Strip targets, terminal labels, depth and reference graph before inference.
    with gzip.open(a.root / "test.jsonl.gz", "rt") as f:
        entries = [(w["uid"], w["initial"]) for line in f for w in [json.loads(line)]]
    jobs = [
        (n, pol, b, s)
        for n in models
        for pol in (
            ["autonomous", "fixed"]
            if models[n].use_end
            else ["historical-wor", "historical-first"]
        )
        for b in a.budgets
        for s in (193, 307)
    ]
    graphs = {}
    path = a.root / ("rollout-" + "-".join(a.models))
    with (
        receiver(a.worker, a.root / "program.json") as (run, frames),
        gzip.open(str(path) + ".jsonl.gz", "wt") as out,
    ):
        for trial in range(a.trials):
            random.Random(811 + trial).shuffle(jobs)
            for n, pol, b, s in jobs:
                for uid, init in entries:
                    result = rollout(
                        models[n], init, run, frames, pol, b, s + int(uid[:8], 16)
                    )
                    # Full graph snapshots go to offline scoring only, outside timing.
                    for obj, key in [(result, "final")] + [
                        (w, "before") for w in result["windows"]
                    ]:
                        raw = json.dumps(obj[key], sort_keys=True)
                        if raw not in graphs:
                            graphs[raw] = len(graphs)
                        obj[key] = graphs[raw]
                    print(
                        json.dumps(
                            dict(
                                uid=uid,
                                model=n,
                                policy=pol,
                                budget=b,
                                seed=s,
                                trial=trial,
                                **result,
                            )
                        ),
                        file=out,
                    )
    with gzip.open(str(path) + ".graphs.gz", "wt") as f:
        json.dump([json.loads(raw) for raw in graphs], f)


if __name__ == "__main__":
    main()
