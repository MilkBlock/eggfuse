"""Construct a locked structural holdout of deeper worlds, after train/validation/test are sealed."""

import argparse
import gzip
import hashlib
import json
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from corpus_graphs import canonical, runtime_rows
from reasoning_corpus import produce


def build(root, old, worker):
    data = root / "data"
    if not (data / "train-100000.jsonl.gz").is_file():
        raise ValueError("seal primary corpus first")
    used = set()
    finals = set()
    for f in [
        *data.glob("*.jsonl.gz"),
        *(old / f"{s}.jsonl.gz" for s in ("train", "test", "validation")),
    ]:
        with gzip.open(f, "rt") as src:
            for line in src:
                w = json.loads(line)
                used.add(w["uid"])
                finals.add(
                    w.get("oid")
                    or hashlib.sha256(canonical(runtime_rows(w["final"]))).hexdigest()
                )
    directory = root / "deep-data"
    directory.mkdir(exist_ok=True)
    selected = []
    bins = Counter()
    block = 0
    with ProcessPoolExecutor(max_workers=6) as pool:
        while len(selected) < 64:
            for pack in pool.map(
                produce,
                [
                    ("challenge", k, data / "program.json", worker)
                    for k in range(block, block + 6)
                ],
            ):
                for w in pack:
                    d = w["depth"]
                    if d is None or d < 7 or w["uid"] in used or w["oid"] in finals:
                        continue
                    band = min(d, 10)
                    if bins[band] >= 16:
                        continue
                    bins[band] += 1
                    selected.append(w)
                    used.add(w["uid"])
                    finals.add(w["oid"])
            block += 6
    with gzip.open(directory / "test.jsonl.gz", "wt") as f:
        for w in selected:
            print(json.dumps(w, separators=(",", ":")), file=f)
    n = len(selected)
    (directory / "card.json").write_text(
        json.dumps(
            {
                "Uin": n,
                "Uout": n,
                "ER": sum(w["nf"] / w["n"] for w in selected) / n,
                "DEPTH": sum(w["depth"] for w in selected) / n,
                "depth_hist": Counter(w["depth"] for w in selected),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for arg in ("root", "old", "worker"):
        p.add_argument(arg, type=Path)
    a = p.parse_args()
    build(a.root, a.old, a.worker)
