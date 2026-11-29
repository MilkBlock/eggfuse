"""Independently saturated calculus structures, deterministic nested prefixes and split isolation."""

from eggfuse.ripsat.data import (
    candidates as candidates,
    composition_candidates as composition_candidates,
    produce as produce,
    build_split,
)

import argparse
import gzip
import hashlib
import json
import shutil
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from corpus_graphs import canonical, runtime_rows


def build(old, root, worker, jobs, goal):
    dataset = root / "data"
    dataset.mkdir(exist_ok=True)
    program = dataset / "program.json"
    shutil.copyfile(old / "program.json", program)
    owners = {}
    inputs = set()
    for path in old.glob("*.jsonl.gz"):
        if path.name not in ("train.jsonl.gz", "test.jsonl.gz", "validation.jsonl.gz"):
            continue
        with gzip.open(path, "rt") as stream:
            for line in stream:
                w = json.loads(line)
                inputs.add(w["uid"])
                owners[
                    hashlib.sha256(canonical(runtime_rows(w["final"]))).hexdigest()
                ] = "previous"
    card = {}
    with ProcessPoolExecutor(max_workers=jobs) as pool:
        for split, limit in (("validation", 64), ("test", 160), ("train", goal)):
            build_split(
                split, limit, dataset, pool, program, worker, jobs, inputs, owners, card
            )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for k in ("old", "root", "worker"):
        p.add_argument(k, type=Path)
    p.add_argument("--jobs", type=int, default=8)
    p.add_argument("--train", type=int, default=100000)
    a = p.parse_args()
    build(a.old, a.root, a.worker, a.jobs, a.train)
