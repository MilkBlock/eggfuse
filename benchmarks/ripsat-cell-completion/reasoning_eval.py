"""Native matrix with the same paid limits and held-out graph identities for every checkpoint."""

import argparse
import gzip
import json
import random
import shutil
from pathlib import Path

import torch

from calculus_model import CalculusPointer
from calculus_rollout import rollout
from native_receiver import receiver


def policy_list(use_end, old_suite):
    if not use_end:
        return [("historical-wor", 8), ("historical-first", 8)]
    return [
        (p, k)
        for p in ("autonomous", "fixed")
        for k in ((8, 16, 32) if old_suite else (8,))
    ]


def evaluate(
    root,
    old,
    worker,
    tags,
    old_suite,
    budgets,
    trials,
    timing_worlds=None,
    deep=False,
    composition=False,
):
    out = root / (
        "composition-native"
        if composition
        else "deep-native"
        if deep
        else "paired-time"
        if timing_worlds
        else "old-window"
        if old_suite
        else "native"
    )
    out.mkdir(exist_ok=True)
    data = (
        old / "test.jsonl.gz"
        if old_suite
        else next((root / "data").glob("test-*.jsonl.gz"))
    )
    if composition:
        data = root / "composition-data/test.jsonl.gz"
    elif deep:
        data = root / "deep-data/test.jsonl.gz"
    if timing_worlds:
        with gzip.open(data, "rt") as f:
            sample = random.Random(8356).sample(list(f), timing_worlds)
        data = out / "test.jsonl.gz"
        with gzip.open(data, "wt") as f:
            f.writelines(sample)
    else:
        shutil.copyfile(data, out / "test.jsonl.gz")
    program = old / "program.json"
    core = json.loads(program.read_text())["source_core"]
    models = {}
    torch.set_num_threads(2)
    for tag in tags:
        if tag == "factorized-random":
            models[tag] = CalculusPointer(len(core["tables"]), 8, False).eval()
            continue
        if tag.startswith("prior-"):
            name = tag.removeprefix("prior-")
            directory = old / name
            use_end = name.startswith("subset-end")
            dims = {}
        else:
            directory = root / tag
            if not (directory / "training.json").is_file():
                raise ValueError(f"training checkpoint incomplete: {tag}")
            conf = json.loads((directory / "config.json").read_bytes())
            use_end = conf.get("use_end", True)
            dims = {k: conf[k] for k in ("width", "layers", "heads")}
        m = CalculusPointer(len(core["tables"]), 8, use_end, **dims).eval()
        m.load_state_dict(
            torch.load(directory / "weights.pt", map_location="cpu", weights_only=True)
        )
        models[tag] = m
    with gzip.open(data, "rt") as src:
        entries = [(v["uid"], v["initial"]) for line in src for v in [json.loads(line)]]
    jobs = [
        (tag, p, cap, b, s)
        for tag, m in models.items()
        for p, cap in (
            [("factorized-random", 8)]
            if tag == "factorized-random"
            else policy_list(m.use_end, old_suite)
        )
        for b in budgets
        for s in (193, 307)
    ]
    path = out / ("rollout-" + "-".join(tags))
    graphs = {}
    with (
        receiver(worker, program) as (run, frames),
        gzip.open(str(path) + ".jsonl.gz", "wt", compresslevel=2) as dest,
        torch.inference_mode(),
    ):
        for trial in range(trials):
            if not timing_worlds:
                random.Random(6401 + trial).shuffle(jobs)
            if timing_worlds:
                schedule = (
                    (job, entry)
                    for entry in entries
                    for job in (jobs if trial % 2 == 0 else jobs[::-1])
                )
            else:
                schedule = ((job, entry) for job in jobs for entry in entries)
            for (tag, p, cap, b, s), (uid, init) in schedule:
                q = rollout(
                    models[tag], init, run, frames, p, b, s + int(uid[:8], 16), cap
                )
                for obj, key in [(q, "final")] + [(w, "before") for w in q["windows"]]:
                    raw = json.dumps(obj[key], sort_keys=True)
                    if raw not in graphs:
                        graphs[raw] = len(graphs)
                    obj[key] = graphs[raw]
                print(
                    json.dumps(
                        dict(
                            uid=uid,
                            model=f"{tag}-w{cap}",
                            policy=p,
                            budget=b,
                            seed=s,
                            trial=trial,
                            **q,
                        ),
                        separators=(",", ":"),
                    ),
                    file=dest,
                )
    with gzip.open(str(path) + ".graphs.gz", "wt") as dest:
        json.dump([json.loads(g) for g in graphs], dest)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for key in ("root", "old", "worker"):
        p.add_argument(key, type=Path)
    p.add_argument("--models", nargs="+", required=True)
    p.add_argument("--old-suite", action="store_true")
    p.add_argument("--budgets", nargs="+", type=int, default=[16, 64])
    p.add_argument("--trials", type=int, default=1)
    p.add_argument("--timing-worlds", type=int)
    p.add_argument("--deep", action="store_true")
    p.add_argument("--composition", action="store_true")
    a = p.parse_args()
    evaluate(
        a.root,
        a.old,
        a.worker,
        a.models,
        a.old_suite,
        a.budgets,
        a.trials,
        a.timing_worlds,
        a.deep,
        a.composition,
    )
