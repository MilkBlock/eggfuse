"""Named-only native replay bridge. Neural decisions receive only the current public view."""

from eggfuse.ripsat.rollout import page as page, rollout

import argparse
import gzip
import json
import random
from pathlib import Path

import torch

from calculus_model import CalculusPointer
from native_receiver import receiver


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
