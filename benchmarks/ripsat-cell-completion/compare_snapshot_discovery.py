"""Enumerate typed public bindings at END, independently of the historical witnesses."""
import argparse
from collections import Counter
import gzip
import itertools
import json
from pathlib import Path
import subprocess
import tempfile


def candidates(prefix, run):
    live = {}
    schemas = {}
    for event in prefix["events"]:
        for item in event:
            if item[0] == "retired":
                raise ValueError("retirement not supported by this panel reader")
            if item[0] == "recipe":
                schemas[item[1]] = json.loads(item[2])[1]
            if item[0] == "updates":
                addr, record = item[2]
                live[addr["token"], addr["op"]] = record
    for kind, rid in prefix["domain"]:
        if kind != "recipe":
            continue
        domains = [[dict(address=dict(token=t, op=o), version=r["version"])
                    for (t, o), r in sorted(live.items()) if r["table"] + 1 == table]
                   for table in schemas[rid]]
        for parents in itertools.product(*domains):
            yield dict(rule=rid, run=run, token=len(prefix["tape"]) + 1, parents=parents)


def evaluate(worker, root, output):
    totals = Counter()
    with tempfile.TemporaryDirectory() as tmp, gzip.open(output, "wt") as out:
        for path in sorted(root.glob("*/*.gz")):
            state = json.loads(gzip.decompress(path.read_bytes()))
            prefix = json.loads(state["prefix"]["payload"])
            src = state["source"]
            qs = list(candidates(prefix, src["run"]))
            assert prefix["tape"] == state["baseline"]["tape"] and src["remaining_page"] > 0
            command = [worker, src["program"], str(Path(tmp) / "frames"), "--propose"]
            pairs = [dict(q, current_snapshot=True) for q in qs]
            tests = [None, *qs, *pairs]
            inputs = [dict(initial=prefix["initial"], through=src["run"],
                           requests=prefix["tape"] + ([q] if q else [])) for q in tests]
            replies = list(map(json.loads, subprocess.check_output(command, text=True,
                input="".join(json.dumps(i) + "\n" for i in inputs)).splitlines()))
            base = replies[0]
            for key in ("counts", "credit", "final"):
                assert base[key] == state["baseline"]["receipt"][key]
            record = dict(state=str(path.relative_to(root)), program=src["program"], alternatives=len(qs))
            for name, results in (("strict", replies[1:1+len(qs)]), ("snapshot", replies[1+len(qs):])):
                good = []
                for q, result in zip(qs, results, strict=True):
                    if dict(result["credit"]["origins"]).get(q["token"], 0) > 0:
                        assert result["counts"]["accepted"] > base["counts"]["accepted"]
                        good.append(q)
                record[name] = good
                totals[name + "_states"] += bool(good)
                totals[name + "_calls"] += len(good)
            totals.update(states=1, candidates=len(qs))
            out.write(json.dumps(record) + "\n")
    print(json.dumps(totals))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("worker", "root", "output"):
        p.add_argument(name, type=Path)
    evaluate(**vars(p.parse_args()))
