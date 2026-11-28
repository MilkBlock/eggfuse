"""Offline comparison of actual source-Run boundaries with independently saturated closures."""

import argparse
import csv
import gzip
import json
from collections import Counter, defaultdict
from pathlib import Path

from corpus_graphs import canonical, runtime_rows


def matched_rows(rows, reference):
    """Map the generated ground e-classes into the reference quotient via constructors."""
    index = {(op, args): cls for op, args, cls in reference}
    mapping = {}
    ready = set()
    pending = list(rows)
    while pending:
        later = []
        for op, args, cls in pending:
            if op in ("RipenInput", "Const", "Var"):
                key = (op, args)
            elif all(c in mapping for c in args):
                key = (op, tuple(mapping[c] for c in args))
            else:
                later.append((op, args, cls))
                continue
            if key not in index:
                raise ValueError("native proposal outside reference closure")
            dest = index[key]
            if mapping.setdefault(cls, dest) != dest:
                raise ValueError("inconsistent generated equality")
            ready.add((key, dest))
        if len(later) == len(pending):
            raise ValueError("unsupported ungrounded class")
        pending = later
    return ready


def stats(c):
    def div(k, n):
        return c[k] / c[n] if c[n] else None

    return dict(
        saturation=div("exact", "worlds"),
        coverage=div("new_rows", "ref_new"),
        early_stop=div("early", "worlds"),
        early_among_end=div("early", "model_end"),
        explicit_true_end=div("right_end", "worlds"),
        post_sat_per_world=div("post_sat_paid", "worlds"),
        repeat_rate=div("repeats", "raw"),
        EPT=div("ops", "paid"),
        EPS=div("ops", "seconds"),
        avg_paid=div("paid", "worlds"),
        **c,
    )


def score(root, ledger=None):
    truth = {}
    with gzip.open(root / "test.jsonl.gz", "rt") as f:
        for line in f:
            w = json.loads(line)
            ref = runtime_rows(w["final"])
            base = matched_rows(runtime_rows(w["initial"]), ref)
            truth[w["uid"]] = (
                canonical(ref, pin_boundaries=True),
                ref,
                base,
                w["depth"],
            )
    paired = {}
    audit = Counter()
    groups = defaultdict(Counter)
    levels = defaultdict(Counter)
    seeds = defaultdict(Counter)
    for path in sorted(root.glob("rollout-*.jsonl.gz")):
        with gzip.open(str(path).replace(".jsonl.gz", ".graphs.gz"), "rt") as f:
            graphs = [runtime_rows(g) for g in json.load(f)]
        exact = [canonical(g, pin_boundaries=True) for g in graphs]
        recalled = {}
        seen = defaultdict(set)
        with gzip.open(path, "rt") as f:
            for line in f:
                q = json.loads(line)
                uid = q["uid"]
                refkey, ref, base, level = truth[uid]
                fin = q["final"]
                if (uid, fin) not in recalled:
                    recalled[uid, fin] = len(matched_rows(graphs[fin], ref) - base)
                success = exact[fin] == refkey
                c = Counter(
                    worlds=1,
                    exact=success,
                    new_rows=recalled[uid, fin],
                    ref_new=len(ref) - len(base),
                    model_end=0,
                    source_schedule=0,
                    paid_cap=0,
                    productive=0,
                    productive_later=0,
                    productive_new_ref=0,
                )
                c[q["reason"]] += 1
                gains = dict(q["credit"]["origins"])
                c.update(
                    paid=len(q["tape"]),
                    ops=sum(gains.values()),
                    seconds=q["seconds"],
                    early=q["reason"] == "model_end" and not success,
                    right_end=q["reason"] == "model_end" and success,
                    source_incomplete=q["reason"] == "source_schedule" and not success,
                    cap_incomplete=q["reason"] == "paid_cap" and not success,
                    met_budget=len(q["tape"]) == q["budget"],
                )
                for t in q["tape"]:
                    c["productive"] += gains.get(t["token"], 0) > 0
                    c["productive_later"] += (
                        t["run"] > 1 and gains.get(t["token"], 0) > 0
                    )
                    newref = any(
                        p["address"]["token"] > 0 or p["version"] > 0
                        for p in t["parents"]
                    )
                    c["productive_new_ref"] += newref and gains.get(t["token"], 0) > 0
                for w in q["windows"]:
                    sat = exact[w["before"]] == refkey
                    c["pre_sat_windows"] += not sat
                    c["sat_windows"] += sat
                    c["post_sat_paid"] += sat * w["paid"]
                    c["raw"] += len(w["raw"])
                    c["repeats"] += len(w["raw"]) - len(set(map(tuple, w["raw"])))
                if ledger is not None:
                    entry = {
                        k: q[k]
                        for k in (
                            "uid",
                            "model",
                            "policy",
                            "budget",
                            "seed",
                            "trial",
                            "reason",
                        )
                    }
                    entry.update(depth=level, **c)
                    print(json.dumps(entry, separators=(",", ":")), file=ledger)
                key = (q["model"], q["policy"], q["budget"])
                rep = (*key, q["seed"], q["trial"])
                if q["policy"] in ("autonomous", "fixed"):
                    pk = (uid, q["model"], q["budget"], q["seed"], q["trial"])
                    side = (q["policy"], q["tape"], success, q["reason"])
                    if pk not in paired:
                        paired[pk] = side
                    else:
                        auto, fixed = sorted([paired.pop(pk), side])
                        if auto[1] != fixed[1][: len(auto[1])]:
                            raise ValueError("policies diverged before first END")
                        audit.update(
                            pairs=1,
                            wrong_end=int(auto[3] == "model_end" and not auto[2]),
                            recovered=int(
                                auto[3] == "model_end" and not auto[2] and fixed[2]
                            ),
                        )
                if uid in seen[rep]:
                    raise ValueError("duplicate")
                seen[rep].add(uid)
                groups[key].update(c)
                levels[(*key, str(level) if level is not None else "Unknown")].update(c)
                seeds[rep].update(c)
        if not seen or any(ids != truth.keys() for ids in seen.values()):
            raise ValueError("missing test worlds")
    if paired:
        raise ValueError("missing fixed or autonomous partner")
    (root / "paired.json").write_text(json.dumps(audit, indent=2))
    for name, fields, data in [
        ("results", [], groups),
        ("by-depth", ["depth"], levels),
        ("by-seed", ["generation_seed", "trial"], seeds),
    ]:
        rows = [
            {**dict(zip(["model", "policy", "budget"] + fields, key)), **stats(c)}
            for key, c in sorted(data.items())
        ]
        with (root / f"{name}.csv").open("w") as out:
            w = csv.DictWriter(out, rows[0], lineterminator="\n")
            w.writeheader()
            w.writerows(rows)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    p.add_argument("--trajectory-ledger", action="store_true")
    a = p.parse_args()
    if a.trajectory_ledger:
        with gzip.open(a.root / "trajectories.jsonl.gz", "wt") as ledger:
            score(a.root, ledger)
    else:
        score(a.root)
