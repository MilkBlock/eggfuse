"""After rollout, join native receipts, pinned e-class graphs, and verified names."""

import argparse
import csv
import gzip
import json
from collections import Counter, defaultdict
from pathlib import Path

from corpus_graphs import canonical, runtime_rows
from corpus_reader import worlds


def summarize(c):
    def ratio(a, b):
        return c[a] / c[b] if c[b] else None

    return dict(
        closure=ratio("exact", "worlds"),
        recall=ratio("found", "targets"),
        EPT=ratio("effective", "paid"),
        EPS=ratio("effective", "elapsed"),
        proposal_repeat=ratio("raw_repeat", "proposals"),
        signed_repeat=ratio("signed_repeat_count", "paid"),
        repeat_while_missing=ratio("repeat_open", "open"),
        cross_batch_repeat_open=ratio("cross_open", "open"),
        same_batch_repeat_open=ratio("same_open", "open"),
        generation_ms=1000 * ratio("generation_s", "worlds"),
        **c,
    )


def main():
    p = argparse.ArgumentParser()
    p.add_argument("corpus", type=Path)
    p.add_argument("root", type=Path)
    a = p.parse_args()
    truth = {}
    for w in worlds(a.corpus, "test"):
        refs = [
            (p["token"], p["op"], q["version"]) for p, q in w["frames"][0]["updates"]
        ]
        gain = dict(w["credit"]["origins"])
        y = set()
        for r in w["requests"]:
            if gain[r["token"]]:
                idx = [
                    refs.index(
                        (p["address"]["token"], p["address"]["op"], p["version"])
                    )
                    for p in r["parents"]
                ]
                y.add((r["rule"], idx[0], idx[1] if len(idx) > 1 else -1))
        truth[w["input_id"]] = (
            canonical(runtime_rows(w["final"]), pin_boundaries=True),
            y,
        )
    groups = defaultdict(Counter)
    by_seed = defaultdict(Counter)
    cases = defaultdict(set)
    paired = {}
    comparisons = Counter()
    for file in sorted(a.root.glob("native-*.jsonl.gz")):
        graphpath = file.name.replace("native-", "endpoints-").replace(
            ".jsonl.", ".json."
        )
        with gzip.open(a.root / graphpath, "rt") as stream:
            graphs = {
                k: canonical(runtime_rows(v), pin_boundaries=True)
                for k, v in json.load(stream).items()
            }
        with gzip.open(file, "rt") as stream:
            for line in stream:
                row = json.loads(line)
                graph, y = truth[row["uid"]]
                issued = []
                seen = set()
                c = Counter()
                for batch in row["trace"]:
                    start_seen = seen.copy()
                    local = set()
                    for item in map(tuple, batch["raw"]):
                        repeat = item in start_seen or item in local
                        c.update(proposals=1, raw_repeat=repeat)
                        if y - start_seen - local:
                            c.update(
                                open=1,
                                repeat_open=repeat,
                                cross_open=item in start_seen,
                                same_open=item not in start_seen and item in local,
                            )
                        local.add(item)
                    sent = list(map(tuple, batch["issued"]))
                    issued.extend(sent)
                    seen.update(sent)
                gains = dict(row["credit"])
                productive = {t for i, t in enumerate(issued, 1) if gains.get(i, 0) > 0}
                c.update(
                    worlds=1,
                    exact=graph == graphs[row["final"]],
                    found=len(productive & y),
                    targets=len(y),
                    paid=row["paid"],
                    signed_repeat_count=len(issued) - len(seen),
                    effective=sum(gains.values()),
                    native_duplicate=row["counts"]["duplicates"],
                    elapsed=row["elapsed"],
                    generation_s=row["generation_s"],
                    met_paid=int(len(issued) == row["budget"]),
                )
                key = (row["tag"], row["chunk"], row["sampler"], row["budget"])
                case_key = (*key, row["seed"], row["trial"])
                if row["uid"] in cases[case_key]:
                    raise ValueError("duplicate world in suite")
                cases[case_key].add(row["uid"])
                if row["sampler"] in ("unique", "iid"):
                    pair = (
                        row["tag"],
                        row["chunk"],
                        row["budget"],
                        row["seed"],
                        row["trial"],
                        row["uid"],
                    )
                    result = (
                        json.dumps([b["raw"] for b in row["trace"]]),
                        graphs[row["final"]],
                        productive,
                    )
                    if pair in paired:
                        other = paired.pop(pair)
                        comparisons.update(
                            pairs=1,
                            changed_proposals=int(other[0] != result[0]),
                            changed_endpoints=int(other[1] != result[1]),
                            changed_productive=int(other[2] != result[2]),
                        )
                    else:
                        paired[pair] = result
                groups[key].update(c)
                by_seed[(*key, row["seed"], row["trial"])].update(c)
    if paired or not cases or any(ids != truth.keys() for ids in cases.values()):
        raise ValueError("incomplete paired suite")
    (a.root / "paired-audit.json").write_text(json.dumps(comparisons, indent=2))
    keys = ["model", "chunk", "sampling", "budget"]
    for name, fields, values in (
        ("scores", keys, groups),
        ("scores-by-seed", keys + ["generation_seed", "trial"], by_seed),
    ):
        rows = [
            dict(**dict(zip(fields, key)), **summarize(c))
            for key, c in sorted(values.items())
        ]
        with (a.root / (name + ".csv")).open("w") as stream:
            w = csv.DictWriter(stream, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)


if __name__ == "__main__":
    main()
