"""Offline audit at the actual last paid window, before the scheduler decides."""

import argparse
import gzip
import json
from collections import Counter
from pathlib import Path

from corpus_graphs import canonical, runtime_rows
from native_receiver import receiver


def audit(old, root, worker):
    with gzip.open(old / "test.jsonl.gz", "rt") as f:
        worlds = {w["uid"]: w for line in f for w in [json.loads(line)]}
    path = next(old.glob("rollout-*.graphs.gz"))
    with gzip.open(path, "rt") as f:
        graphs = json.load(f)
    counts = Counter()
    records = []
    with (
        receiver(worker, old / "program.json") as (run, _frames),
        gzip.open(str(path).replace(".graphs.gz", ".jsonl.gz"), "rt") as src,
    ):
        for line in src:
            row = json.loads(line)
            if (row["trial"], row["budget"], row["policy"]) != (0, 64, "autonomous"):
                continue
            counts["runs"] += 1
            if row["reason"] != "source_schedule":
                continue
            w = worlds[row["uid"]]
            if canonical(
                runtime_rows(graphs[row["final"]]), pin_boundaries=True
            ) == canonical(runtime_rows(w["final"]), pin_boundaries=True):
                continue
            tape = row["tape"]
            n = tape[-1]["run"]
            prefix = [r for r in tape if r["run"] < n]
            q = run(w["initial"], tape, through=n)
            if q["final"] != graphs[row["final"]] or "last_run_changed" not in q:
                raise ValueError("boundary mismatch")
            step_gain = sum(v for i, v in q["credit"]["origins"] if i > len(prefix))
            prior = run(w["initial"], prefix, through=n - 1, audit_next=True)
            found = []
            for r in prior["offline_next"]:
                token = len(prefix) + 1
                z = run(w["initial"], prefix + [dict(r, token=token)], through=n)
                if dict(z["credit"]["origins"]).get(token, 0):
                    found.append(r)
            earlier = []
            if not found:
                for window in range(n - 1, 0, -1):
                    base = [t for t in tape if t["run"] < window]
                    issued = [t for t in tape if t["run"] <= window]
                    original = run(w["initial"], issued, through=window)
                    actual = canonical(
                        runtime_rows(original["final"]), pin_boundaries=True
                    )
                    candidates = run(
                        w["initial"], base, through=window - 1, audit_next=True
                    )["offline_next"]
                    for candidate in candidates:
                        number = len(issued) + 1
                        amended = run(
                            w["initial"],
                            issued + [dict(candidate, token=number)],
                            through=window,
                        )
                        if (
                            dict(amended["credit"]["origins"]).get(number, 0)
                            and canonical(
                                runtime_rows(amended["final"]), pin_boundaries=True
                            )
                            != actual
                        ):
                            earlier.append({"window": window, "request": candidate})
                    if earlier:
                        break
            counts["earlier_witness"] += bool(earlier)
            counts.update(
                incomplete=1,
                unchanged=int(not q["last_run_changed"]),
                zero_credit=int(not step_gain),
                available=int(bool(found)),
            )
            records.append(
                {
                    "uid": w["uid"],
                    "model": row["model"],
                    "seed": row["seed"],
                    "window": n,
                    "last_paid": len(tape) - len(prefix),
                    "last_counts": {
                        k: v - prior["counts"].get(k, 0)
                        for k, v in q["counts"].items()
                        if isinstance(v, int)
                    },
                    "changed": q["last_run_changed"],
                    "last_gain": step_gain,
                    "offline_productive": found,
                    "earlier_additive_witnesses": earlier,
                }
            )
    (root / "close-audit.json").write_text(
        json.dumps({"counts": counts, "records": records}, indent=2)
    )
    print(counts)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for k in ("old", "root", "worker"):
        p.add_argument(k, type=Path)
    a = p.parse_args()
    audit(a.old, a.root, a.worker)
