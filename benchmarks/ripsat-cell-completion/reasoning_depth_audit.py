"""Compare deep-transfer cohorts at fixed training exposure and effective-rule support."""

import argparse
import gzip
import json
from collections import Counter
from pathlib import Path


def worlds(files):
    for path in files:
        with gzip.open(path, "rt") as f:
            for line in f:
                yield json.loads(line)


def audit(root):
    cases = list(worlds([root / "deep-data/test.jsonl.gz"]))
    outcomes = list(worlds([root / "deep-native/trajectories.jsonl.gz"]))
    summary = {}
    for tag, cap, shallow in (
        ("20k-u1000-shallow-s71", 1000, True),
        ("20k-u1000-s71", 1000, False),
        ("100k-u10000-shallow-s113", 10000, True),
        ("100k-u10000-s113", 10000, False),
    ):
        types, signatures, depths = Counter(), Counter(), Counter()
        n = 0
        for w in worlds(sorted((root / "data").glob("train-*.jsonl.gz"))):
            if shallow and (w["depth"] is None or w["depth"] > 3):
                continue
            depths[str(w["depth"])] += 1
            signatures[tuple(w["rules"])] += 1
            for _, labels, _ in w["states"]:
                types.update(t[0] for t in labels)
            n += 1
            if n == cap:
                break
        same = {w["uid"] for w in cases if tuple(w["rules"]) in signatures}
        rows = [
            r
            for r in outcomes
            if r["model"] == tag + "-w8" and r["policy"] == "autonomous"
        ]
        if len(rows) != 2 * len(cases):
            raise ValueError(f"missing deep native results for {tag}")
        summary[tag] = {
            "train_worlds": n,
            "train_depth": depths,
            "train_rules": types,
            "rule_signatures": {str(k): v for k, v in signatures.items()},
            "deep_same_signature": len(same),
            "success_same": sum(r["exact"] for r in rows if r["uid"] in same),
            "attempts_same": sum(r["uid"] in same for r in rows),
            "success_other": sum(r["exact"] for r in rows if r["uid"] not in same),
            "attempts_other": sum(r["uid"] not in same for r in rows),
        }
    (root / "depth-support.json").write_text(json.dumps(summary, indent=2))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    audit(p.parse_args().root)
