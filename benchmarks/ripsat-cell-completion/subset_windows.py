"""Offline cross-publication check on native, multi-window single-ruleset examples."""

import argparse
import gzip
import json
from collections import Counter
from pathlib import Path

from native_receiver import receiver
from pattern_preview import initial_rows, purified_entries, term


def verify(data, worker, output):
    entries = {
        "\n".join(map(term, roots)): initial_rows(roots) for roots in purified_entries()
    }
    totals = Counter()
    records = []
    with (
        receiver(worker, data / "program.json") as (run, frames),
        gzip.open(data / "worlds.jsonl.gz", "rt") as src,
    ):
        for line in src:
            w = json.loads(line)
            gains = dict(w["credit"]["origins"])
            init = entries[w["entry"]]
            for window in sorted({t["run"] for t in w["requests"] if t["run"] > 1}):
                prefix = [t for t in w["requests"] if t["run"] < window]
                positive = [
                    t for t in w["requests"] if t["run"] == window and gains[t["token"]]
                ]
                if not positive:
                    continue
                run(init, prefix)
                live = {}
                initial = None
                observed = False
                for record in frames.read_text().splitlines():
                    f = json.loads(record)
                    if f["run"] > window:
                        break
                    for a in f["retired"]:
                        live.pop((a["token"], a["op"]), None)
                    for a, s in f["updates"]:
                        live[a["token"], a["op"]] = s["version"]
                    if initial is None:
                        initial = live.copy()
                    if f["run"] == window:
                        observed = True
                if not observed:
                    raise ValueError("second view absent")
                for t in positive:
                    parents = [
                        (p["address"]["token"], p["address"]["op"], p["version"])
                        for p in t["parents"]
                    ]
                    if not all(live.get((o, p)) == v for o, p, v in parents):
                        raise ValueError("target requires hidden reference")
                    q = run(init, [*prefix, t])
                    verified = (
                        not q["unused"]
                        and dict(q["credit"]["origins"]).get(t["token"], 0) > 0
                    )
                    fresh = any(initial.get((o, p)) != v for o, p, v in parents)
                    totals.update(
                        tested=1, verified=verified, consumes_new_version=fresh
                    )
                    records.append(
                        {
                            "uid": w["input_id"],
                            "run": window,
                            "request": t,
                            "changed_reference": fresh,
                            "verified": verified,
                        }
                    )
                totals["later_windows"] += 1
    output.write_text(json.dumps({"totals": totals, "records": records}, indent=2))
    print(totals)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for key in ("data", "worker", "output"):
        p.add_argument(key, type=Path)
    a = p.parse_args()
    verify(a.data, a.worker, a.output)
