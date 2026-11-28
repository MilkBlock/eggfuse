"""Offline scored replay. Only model-specified complete requests enter the native receiver."""

import argparse
from collections import Counter
from contextlib import contextmanager
import gzip
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time

from corpus_graphs import Donor, canonical, native_rows, runtime_rows
from corpus_reader import worlds
from pattern_preview import initial_rows, purified_entries, calculus_entries, term


@contextmanager
def receiver(worker, program):
    with tempfile.TemporaryDirectory() as tmp:
        frames = Path(tmp) / "frames"
        proc = subprocess.Popen(
            [worker, program, frames, "--propose"],
            stdin=-1,
            stdout=-1,
            text=True,
            env={**os.environ, "EGGFUSE_REPLAY_FIELD_VALUES": "1"},
        )

        def run(ir, requests):
            proc.stdin.write(json.dumps(dict(initial=ir, requests=requests)) + "\n")
            proc.stdin.flush()
            result = json.loads(proc.stdout.readline())
            return result

        try:
            yield run, frames
        finally:
            proc.stdin.close()
            if proc.wait():
                raise RuntimeError("receiver failed")


def check_edges(root, kind, worker):
    data = root / kind
    entries = {
        "\n".join(map(term, roots)): initial_rows(roots)
        for roots in (purified_entries() if kind == "purified" else calculus_entries())
    }
    counts = Counter()
    with (
        receiver(worker, data / "program.json") as (run, _),
        gzip.open(data / "worlds.jsonl.gz", "rt") as source,
        (data / "interventions.jsonl").open("w") as log,
    ):
        for line in source:
            w = json.loads(line)
            roots = entries[w["entry"]]
            credited = dict(w["credit"]["origins"])
            # Each comparison withholds just the identified producer; all other named requests stay fixed.
            edges = w["positive_parent_edges"]
            for parent in sorted({e[0] for e in edges}):
                q = run(roots, [t for t in w["requests"] if t["token"] != parent])
                after = dict(q["credit"]["origins"])
                children = {e[-1] for e in edges if e[0] == parent}
                lost = [t for t in children if credited[t] and not after.get(t)]
                if set(lost) != children:
                    raise ValueError(
                        "native receiver credited a dependent after withholding its named producer"
                    )
                counts["branches"] += 1
                counts["lost_dependent_requests"] += len(lost)
                changed = canonical(
                    runtime_rows(q["final"]), pin_boundaries=True
                ) != canonical(runtime_rows(w["final"]), pin_boundaries=True)
                counts["closure_changed"] += changed
                log.write(
                    json.dumps(
                        dict(
                            input_id=w["input_id"],
                            withheld=parent,
                            lost=lost,
                            changed=changed,
                            unused=q["unused"],
                            counts=q["counts"],
                        )
                    )
                    + "\n"
                )
    (data / "ablation.json").write_text(json.dumps(counts, indent=2))
    return counts


def rule_removal_controls(root):
    """Resaturate each diagnostic from scratch, allowing all alternate proofs."""
    results = {}
    cases = [
        ("purified", "008", "(rewrite (Sub a a)", "Const"),
        ("calculus", "000", "(rewrite (Diff x (Add", "Cos"),
    ]
    with tempfile.TemporaryDirectory() as scratch:
        tmp = Path(scratch)
        for kind, example, starts, absent in cases:
            source = (root / kind / "examples" / (example + ".egg")).read_text()
            filtered = [
                line for line in source.splitlines() if not line.startswith(starts)
            ]
            if len(filtered) != len(source.splitlines()) - 1:
                raise ValueError("diagnostic producer not identified exactly once")
            counts = {}
            for name, code in [
                ("original", source),
                ("without_producer_rule", "\n".join(filtered)),
            ]:
                egg = tmp / "case.egg"
                egg.write_text(code)
                subprocess.run(
                    ["egglog", "--to-json", "--save-report", tmp / "report", egg],
                    cwd=tmp,
                    check=True,
                    capture_output=True,
                    timeout=15,
                )
                if json.loads((tmp / "report").read_bytes())["iterations"][-1][
                    "rule_set_report"
                ]["changed"]:
                    raise ValueError("no native fixed point")
                rows = native_rows(json.loads((tmp / "case.json").read_bytes()))
                counts[name] = sum(op == absent for op, _, _ in rows)
            if counts["original"] != 1 or counts["without_producer_rule"]:
                raise ValueError("unexpected counterfactual effect")
            results[kind] = dict(example=example, observed_table=absent, **counts)
    (root / "rule-removal.json").write_text(json.dumps(results, indent=2) + "\n")
    return results


def field_token(t):
    return t["rule"], tuple(
        (p["address"]["token"], p["address"]["op"], p["version"]) for p in t["parents"]
    )


def check_predictions(corpus, out, worker):
    donors = {
        i: Donor(json.loads((corpus / f"donors/donor-{i}.json").read_bytes()))
        for i in (3, 6)
    }
    test = {}
    for w in worlds(corpus, "test"):
        ir, entry, _ = donors[w["donor"]].materialize(w["source_rows"])
        if w["entry"] != entry:
            raise ValueError("native entry reconstruction differs")
        test[w["input_id"]] = ir, w
    results = {}
    with receiver(worker, corpus / "recipe/program.json") as (run, frames):
        for path in sorted(
            [
                *out.glob("neural-*.jsonl"),
                *out.glob("uniform-*.jsonl"),
                *out.glob("typed-*.jsonl"),
            ]
        ):
            counts = Counter()
            with (out / f"replay-{path.stem}.jsonl").open("w") as ledger:
                seen = set()
                for line in path.read_text().splitlines():
                    proposal = json.loads(line)
                    uid = proposal["input_id"]
                    if uid in seen:
                        raise ValueError("duplicate test entry")
                    seen.add(uid)
                    ir, w = test[uid]
                    req = proposal["requests"]
                    start = time.perf_counter()
                    q = run(ir, req)
                    counts["elapsed"] += (
                        proposal["generation_s"] + time.perf_counter() - start
                    )
                    with frames.open() as f:
                        if json.loads(f.readline()) != w["frames"][0]:
                            raise ValueError("initial native public addresses changed")
                    eq = canonical(
                        runtime_rows(w["final"]), pin_boundaries=True
                    ) == canonical(runtime_rows(q["final"]), pin_boundaries=True)
                    left = dict(w["credit"]["origins"])
                    right = dict(q["credit"]["origins"])
                    expected = {
                        field_token(t) for t in w["requests"] if left[t["token"]]
                    }
                    found = {
                        field_token(t) for t in req if right.get(t["token"], 0) > 0
                    }
                    counts.update(
                        worlds=1,
                        exact_graph=eq,
                        nontrivial=int(bool(expected)),
                        nontrivial_solved=bool(expected) and eq,
                        productive=len(expected),
                        recovered=len(found & expected),
                        paid=len(req),
                        effective=sum(right.values()),
                        unused=q["unused"],
                        accepted=q["counts"]["accepted"],
                        duplicates=q["counts"]["duplicates"],
                    )
                    counts.update(q["counts"]["rejected"])
                    ledger.write(
                        json.dumps(
                            dict(
                                input_id=uid,
                                exact=eq,
                                productive=len(expected),
                                recovered=len(expected & found),
                                native=q,
                            )
                        )
                        + "\n"
                    )
            if seen != set(test):
                raise ValueError("incomplete test split")
            results[path.stem] = dict(
                counts,
                reference_computation_recall=counts["recovered"] / counts["productive"],
                EPT=counts["effective"] / counts["paid"],
                measured_EPS=counts["effective"] / counts["elapsed"],
            )
    (out / "native.json").write_text(json.dumps(results, indent=2) + "\n")
    return results


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("worker", type=Path)
    p.add_argument("review", type=Path)
    p.add_argument("corpus", type=Path)
    p.add_argument("training", type=Path)
    a = p.parse_args()
    for k in ("purified", "calculus"):
        print(k, check_edges(a.review, k, a.worker))
    print(rule_removal_controls(a.review))
    print(check_predictions(a.corpus, a.training, a.worker))
