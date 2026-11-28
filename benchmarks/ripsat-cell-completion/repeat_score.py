"""Score blinded receiver outputs after timing; account for late native responses separately."""

import argparse
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
from corpus_graphs import canonical, runtime_rows
from corpus_reader import worlds
from review_native import field_token


def main():
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    p.add_argument("corpus", type=Path)
    a = p.parse_args()
    truth = {}
    for w in worlds(a.corpus, "test"):
        gains = dict(w["credit"]["origins"])
        targets = {field_token(t) for t in w["requests"] if gains[t["token"]]}
        truth[w["input_id"]] = (
            canonical(runtime_rows(w["final"]), pin_boundaries=True),
            targets,
        )
    ntrue = sum(len(t) for _, t in truth.values())
    by_case = []
    groups = defaultdict(Counter)
    compute = {}
    for filename in sorted(a.root.glob("cases*.jsonl.gz")):
        graphs = json.loads(
            gzip.open(
                a.root
                / filename.name.replace("cases", "graphs").replace("jsonl", "json"),
                "rt",
            ).read()
        )
        graph_ids = {
            k: canonical(runtime_rows(v), pin_boundaries=True)
            for k, v in graphs.items()
        }
        with gzip.open(filename, "rt") as f:
            for line in f:
                case = json.loads(line)
                c = Counter(
                    runs=1,
                    elapsed=case["elapsed"],
                    worlds=len(truth),
                    targets=ntrue,
                    exact=sum(not t for _, t in truth.values()),
                )
                seen = set()
                for row in case["rows"]:
                    uid = row["uid"]
                    if uid in seen or row["unused"]:
                        raise ValueError("repeated world or unsent request")
                    seen.add(uid)
                    key, targets = truth[uid]
                    correct = graph_ids[row["final"]] == key
                    probs = dict(row["credit"])
                    found = {
                        (r, tuple(tuple(p) for p in parents))
                        for i, (r, parents) in enumerate(row["requests"], 1)
                        if probs.get(i, 0)
                    }
                    effective = sum(probs.values())
                    w = row["work"]
                    c.update(
                        paid=w["paid"],
                        macs=w["macs"],
                        draws=w["draws"],
                        named_repeats=w["paid"] - w["distinct"],
                        native_duplicates=row["counts"]["duplicates"],
                        all_effective=effective,
                        started=1,
                    )
                    if case["condition"] in ("compute", "draw32"):
                        if (
                            case["condition"] == "compute"
                            and not 0 <= w["cap"] - w["macs"] < 3 * 32**2 + 64 * w["n"]
                        ):
                            raise ValueError("neural compute mismatch")
                        # Both samplers receive the exact same full proposals at matched work.
                        k = (
                            case["condition"],
                            case["model"],
                            case["depth"],
                            case["seed"],
                            uid,
                        )
                        t = tuple(
                            (r, tuple(map(tuple, ps))) for r, ps in row["requests"]
                        )
                        unique = tuple(dict.fromkeys(t))
                        paired = (
                            unique,
                            w["macs"],
                            w["draws"],
                            graph_ids[row["final"]],
                            tuple(sorted(found)),
                        )
                        if k in compute and paired != compute[k]:
                            raise ValueError(
                                "matched neural draws differ in requests, graph score or effects"
                            )
                        compute[k] = paired
                        c["cap"] += w["cap"]
                    if row["on_time"]:
                        c.update(
                            returned=1,
                            exact=int(correct) - int(not targets),
                            effective=effective,
                            found=len(found & targets),
                        )
                    else:
                        c.update(late_paid=w["paid"], late_effective=effective)
                if not case["condition"].endswith("wall") and len(seen) != len(truth):
                    raise ValueError("missed evaluation state")
                tag = (case["condition"], case["model"], case["depth"], case["policy"])
                groups[tag].update(c)
                by_case.append(
                    dict(tag=tag, trial=case["trial"], seed=case["seed"], **c)
                )
    result = []
    for tag, c in sorted(groups.items()):
        result.append(
            dict(
                condition=tag[0],
                model=tag[1],
                depth=tag[2],
                policy=tag[3],
                closure=c["exact"] / c["worlds"],
                recall=c["found"] / c["targets"],
                EPT=c["all_effective"] / c["paid"],
                EPS=c["all_effective"] / c["elapsed"],
                deadline_EPT=c["effective"] / c["paid"],
                deadline_EPS=c["effective"] / c["elapsed"],
                returned_per_suite=c["returned"] / c["runs"],
                macs_per_suite=c["macs"] / c["runs"],
                paid_per_suite=c["paid"] / c["runs"],
                **c,
            )
        )
    (a.root / "scores.json").write_text(json.dumps(result, indent=2) + "\n")
    (a.root / "scores-by-seed.json").write_text(json.dumps(by_case, indent=2) + "\n")


if __name__ == "__main__":
    main()
