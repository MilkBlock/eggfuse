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


def build(root, old, worker, composition=False):
    data = root / "data"
    if not (data / "train-100000.jsonl.gz").is_file():
        raise ValueError("seal primary corpus first")
    used = set()
    finals = set()
    for f in [
        *data.glob("*.jsonl.gz"),
        *([root / "deep-data/test.jsonl.gz"] if composition else []),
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
    directory = root / ("composition-data" if composition else "deep-data")
    directory.mkdir(exist_ok=True)
    selected = []
    bins = Counter()
    block = 0
    with ProcessPoolExecutor(max_workers=6) as pool:
        while len(selected) < (48 if composition else 64):
            for pack in pool.map(
                produce,
                [
                    (
                        "composition" if composition else "challenge",
                        k,
                        data / "program.json",
                        worker,
                    )
                    for k in range(block, block + 6)
                ],
            ):
                for w in pack:
                    if w["uid"] in used or w["oid"] in finals:
                        continue
                    if composition:
                        count = len(w["rules"])
                        if count < 2:
                            continue
                        band = "2-4" if count <= 4 else "5-6" if count <= 6 else "7-8"
                    else:
                        d = w["depth"]
                        if d is None or d < 7:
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
    known = [w["depth"] for w in selected if w["depth"] is not None]
    (directory / "card.json").write_text(
        json.dumps(
            {
                "Uin": n,
                "Uout": n,
                "ER": sum(w["nf"] / w["n"] for w in selected) / n,
                "DEPTH": sum(known) / len(known) if known else None,
                "depth_hist": Counter(w["depth"] for w in selected),
                "effective_rule_types": Counter(len(w["rules"]) for w in selected),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for arg in ("root", "old", "worker"):
        p.add_argument(arg, type=Path)
    p.add_argument("--composition", action="store_true")
    a = p.parse_args()
    build(a.root, a.old, a.worker, a.composition)
