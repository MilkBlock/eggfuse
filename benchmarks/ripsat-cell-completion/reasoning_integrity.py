"""Offline audit of structural separation, active rules and quarantined exports."""

import argparse
import gzip
import hashlib
import json
import random
import subprocess
import tempfile
from collections import Counter
from pathlib import Path

from check_purified import SCHEDULE
from corpus_graphs import canonical, native_rows, runtime_rows
from pattern_preview import CALCULUS
from reasoning_corpus import candidates, composition_candidates


def verify(root, old, worker):
    inputs, outputs = {}, {}
    stats = {}
    groups = {
        "previous": [
            old / f"{part}.jsonl.gz" for part in ("train", "test", "validation")
        ]
    }
    for split in ("test", "validation", "train"):
        groups[split] = sorted((root / "data").glob(f"{split}-*.jsonl.gz"))
    for split in ("deep", "composition"):
        path = root / f"{split}-data" / "test.jsonl.gz"
        if path.is_file():
            groups[split] = [path]
    for split, paths in groups.items():
        if not paths:
            raise ValueError(f"missing corpus split {split}")
        rules = Counter()
        n = 0
        for path in paths:
            with gzip.open(path, "rt") as f:
                for line in f:
                    w = json.loads(line)
                    uid = w["uid"]
                    oid = (
                        w.get("oid")
                        or hashlib.sha256(
                            canonical(runtime_rows(w["final"]))
                        ).hexdigest()
                    )
                    if uid in inputs or outputs.setdefault(oid, split) != split:
                        raise ValueError("structural overlap")
                    inputs[uid] = split
                    if split != "previous":
                        if "final" in w and (
                            oid
                            != hashlib.sha256(
                                canonical(runtime_rows(w["final"]))
                            ).hexdigest()
                            or uid
                            != hashlib.sha256(
                                canonical(runtime_rows(w["initial"]))
                            ).hexdigest()
                        ):
                            raise ValueError("evaluation identity mismatch")
                        for xs, ys, end in w["states"]:
                            if len(ys) != len(set(map(tuple, ys))):
                                raise ValueError(
                                    "duplicate target within a publication"
                                )
                            if bool(ys) == end or any(
                                not (
                                    0 <= r < 8 and 0 <= a < len(xs) and 0 <= b < len(xs)
                                )
                                for r, a, b in ys
                            ):
                                raise ValueError("invalid complete target")
                            rules.update(r for r, _, _ in ys)
                    n += 1
        stats[split] = {"worlds": n, "targets_by_rule": rules}
    diagnostics = []
    for path in sorted((root / "data/disagreements").glob("*.json")):
        split, block = path.stem.split("-")
        entries = {
            r["entry"].removeprefix("(pop)\n(push)\n").strip(): r["uid"]
            for r in json.loads(path.read_text())
        }
        rng = random.Random(f"reasoning-v1/{split}/{int(block)}")
        gen = composition_candidates(rng) if split == "composition" else candidates(rng)
        for _ in range(32):
            ir, entry = next(gen)
            if entry not in entries:
                continue
            with tempfile.TemporaryDirectory() as td:
                tmp = Path(td)
                f = tmp / "calculus.egg"
                f.write_text(
                    CALCULUS.read_text().split("\n;; Local input\n")[0]
                    + entry
                    + "\n"
                    + SCHEDULE
                )
                native = json.loads(
                    subprocess.check_output(
                        [worker, root / "data/program.json", tmp / "frames"],
                        input=json.dumps(ir) + "\n",
                        text=True,
                    )
                )
                ref = canonical(runtime_rows(native["final"]), pin_boundaries=True)
                match = []
                for limit in (40, 100000):
                    subprocess.run(
                        [
                            "egglog",
                            "--to-json",
                            "--max-calls-per-function",
                            str(limit),
                            f,
                        ],
                        cwd=tmp,
                        capture_output=True,
                        check=True,
                    )
                    rows = native_rows(json.loads(f.with_suffix(".json").read_text()))
                    match.append(canonical(rows, pin_boundaries=True) == ref)
                diagnostics.append(
                    {
                        "uid": entries.pop(entry),
                        "default_export_equal": match[0],
                        "large_export_equal": match[1],
                    }
                )
        if entries:
            raise ValueError("unreproduced rejected entry")
    result = {
        "splits": stats,
        "disjoint_input_and_final": True,
        "quarantine": diagnostics,
    }
    (root / "integrity.json").write_text(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for arg in ("root", "old", "worker"):
        p.add_argument(arg, type=Path)
    a = p.parse_args()
    print(verify(a.root, a.old, a.worker))
