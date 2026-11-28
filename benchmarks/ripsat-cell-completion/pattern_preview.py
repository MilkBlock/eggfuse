"""Build small offline pattern-composition corpora with native named evidence."""

import argparse
from collections import Counter
import gzip
import hashlib
import json
import os
from pathlib import Path
import random
import shutil
import subprocess
import tempfile

from check_purified import FILE, SCHEDULE, SHA
from corpus_graphs import canonical, depth, native_rows, runtime_rows

CALCULUS = FILE.with_name("math-20-calculus-review-v1.egg")


def term(node):
    return (
        "("
        + " ".join(
            [node[0], *(term(a) if isinstance(a, tuple) else str(a) for a in node[1:])]
        )
        + ")"
    )


def initial_rows(roots):
    nodes = {}
    rows = []

    def visit(n):
        if n not in nodes:
            fields = [
                visit(a) if isinstance(a, tuple) else {"sort": "i64", "value": a}
                for a in n[1:]
            ]
            nodes[n] = {"eq": f"Value({len(rows)})", "sort": "Math"}
            rows.append(dict(table=n[0], values=[*fields, nodes[n]], subsumed=False))
        return nodes[n]

    for root in roots:
        visit(root)
    return rows


def calculus_entries():
    rng = random.Random(732)
    for i in range(400):
        diff = i % 2 == 0
        x = ("RipenInput", rng.randrange(100, 500))
        y = ("RipenInput", rng.randrange(501, 999))
        body = (rng.choice(("Cos", "Sin")), x)
        for _ in range(1 + (i // 2) % 6):
            side = rng.choice([x, y, ("Sin", x), ("Cos", y), ("Sin", y), body])
            op = rng.choice(("Add", "Mul") if diff else ("Add", "Sub"))
            body = (op, body, side) if rng.randrange(2) else (op, side, body)
        yield [("Diff", x, body) if diff else ("Integral", body, x)]


def purified_entries():
    x = ("RipenInput", 0)
    yield [("Integral", ("Diff", x, ("Sin", x)), x)]
    yield [("Diff", x, ("Integral", ("Cos", x), x))]
    for k in range(1, 8):
        body = ("Sub", x, x)
        for j in range(k):
            body = ("Mul", ("RipenInput", j + 1), body)
        yield [body]
    rng = random.Random(1281)
    for i in range(300):
        k = i % 6 + 1
        body = ("Sub", x, x)
        for j in range(k):
            factor = ("RipenInput", j + 1)
            for _ in range(rng.randrange(1, 3)):
                factor = (rng.choice(("Ln", "Sqrt", "Sin", "Cos")), factor)
            body = ("Mul", factor, body)
        yield [body]


def zero_chain_depth(root, world):
    """Sandwich a semantic lower bound by the last productive synchronous round."""
    seen = set()
    node = root
    while node[0] == "Mul":
        factor, node = node[1:]
        while factor[0] in ("Ln", "Sqrt", "Sin", "Cos"):
            factor = factor[1]
        if factor[0] != "RipenInput" or factor in seen:
            return None
        seen.add(factor)
    if (
        not seen
        or node[0] != "Sub"
        or node[1] != node[2]
        or node[1][0] != "RipenInput"
        or node[1] in seen
    ):
        return None
    gains = dict(world["credit"]["origins"])
    positive = [t for t in world["requests"] if gains[t["token"]]]
    d = 1 + len(seen)
    # No starting zero, entry unions or dependent factors. Swapping Mul creates
    # an alternate representation within its own class. Only Sub can introduce
    # zero, and only Mul-zero can transmit it across each successive product.
    if any(t["rule"] not in (1, 3, 5) for t in positive):
        return None
    if sorted((t["run"], t["rule"]) for t in positive if t["rule"] != 1) != [
        (1, 5),
        *((j, 3) for j in range(2, d + 1)),
    ]:
        return None
    if max(t["run"] for t in positive) != d:
        return None
    facts = {(op, args): cls for op, args, cls in runtime_rows(world["final"])}

    def lookup(n):
        return facts[
            n[0], tuple(lookup(v) if isinstance(v, tuple) else v for v in n[1:])
        ]

    if lookup(root) != facts["Const", (0,)]:
        raise ValueError("zero-chain final equality failed")
    return d


def main():
    p = argparse.ArgumentParser()
    p.add_argument("kind", choices=["purified", "calculus"])
    p.add_argument("program", type=Path)
    p.add_argument("worker", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--limit", type=int, default=96)
    a = p.parse_args()
    recipe = FILE if a.kind == "purified" else CALCULUS
    pre = recipe.read_text().split("\n;; Local input\n")[0]
    expected = (
        SHA
        if a.kind == "purified"
        else "6bfa7485f956243507c2c2a0b39a7c4e9e502f75131fa7b485ddeec89c37a17b"
    )
    if hashlib.sha256(pre.encode()).hexdigest() != expected:
        raise ValueError("recipe fingerprint differs from pattern contract")
    out = a.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    (out / "examples").mkdir()
    shutil.copyfile(recipe, out / "rules.egg")
    shutil.copyfile(a.program, out / "program.json")
    inputs, outputs, counts, rules, arities, pairs, depths = (
        set(),
        set(),
        Counter(),
        Counter(),
        Counter(),
        Counter(),
        Counter(),
    )
    ers = []
    with (
        tempfile.TemporaryDirectory() as td,
        gzip.open(out / "worlds.jsonl.gz", "wt") as tape,
    ):
        tmp = Path(td)
        engine = subprocess.Popen(
            [a.worker, a.program, tmp / "frames"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
            env={**os.environ, "EGGFUSE_REPLAY_FIELD_VALUES": "1"},
        )
        try:
            for roots in (
                purified_entries() if a.kind == "purified" else calculus_entries()
            ):
                ir = initial_rows(roots)
                if len(ir) > 20:
                    counts["oversize"] += 1
                    continue
                before = canonical(runtime_rows(ir))
                if before in inputs:
                    counts["duplicate_input"] += 1
                    continue
                entry = "\n".join(map(term, roots))
                src = out / "examples" / f"{len(inputs):03}.egg"
                src.write_text(pre + "\n" + entry + "\n" + SCHEDULE + "\n")
                # Export initial/final as two snapshots in a single original egglog process.
                (tmp / "init.egg").write_text(pre + "\n" + entry + "\n")
                (tmp / "close.egg").write_text(SCHEDULE)
                subprocess.run(
                    [
                        "egglog",
                        "--to-json",
                        "--save-report",
                        tmp / "report",
                        tmp / "init.egg",
                        tmp / "close.egg",
                    ],
                    cwd=tmp,
                    check=True,
                    capture_output=True,
                    timeout=15,
                )
                rounds = json.loads((tmp / "report").read_text())["iterations"]
                if not rounds or rounds[-1]["rule_set_report"]["changed"]:
                    raise ValueError("missing independent native fixed point")
                engine.stdin.write(json.dumps(ir) + "\n")
                engine.stdin.flush()
                w = json.loads(engine.stdout.readline())
                a0, z = runtime_rows(w["initial"]), runtime_rows(w["final"])
                for rows, name in [(a0, "init"), (z, "close")]:
                    observed = native_rows(
                        json.loads((tmp / f"{name}.json").read_bytes())
                    )
                    if canonical(rows, pin_boundaries=True) != canonical(
                        observed, pin_boundaries=True
                    ):
                        raise ValueError(f"entry {src.name} differs at {name}")
                after = canonical(z)
                d = depth(w)
                w["depth_evidence"] = "named-parents" if d is not None else "unknown"
                if a.kind == "purified" and d is None:
                    d = zero_chain_depth(roots[0], w)
                    if d is not None:
                        w["depth_evidence"] = "zero-chain-certificate"
                gains = dict(w["credit"]["origins"])
                req = {t["token"]: t for t in w["requests"]}
                links = []
                for t in w["requests"]:
                    if gains[t["token"]]:
                        rules[t["rule"]] += 1
                        arities[len(t["parents"])] += 1
                        for parent in t["parents"]:
                            producer = req.get(parent["address"]["token"])
                            if producer:
                                edge = [
                                    producer["token"],
                                    parent["address"]["op"],
                                    parent["version"],
                                    t["token"],
                                ]
                                links.append(edge)
                                pairs[f"{producer['rule']}->{t['rule']}"] += 1
                w.update(
                    entry=entry,
                    input_id=hashlib.sha256(before).hexdigest(),
                    output_id=hashlib.sha256(after).hexdigest(),
                    depth=d,
                    positive_tokens=sum(n > 0 for n in gains.values()),
                    positive_parent_edges=links,
                )
                tape.write(json.dumps(w, separators=(",", ":")) + "\n")
                inputs.add(before)
                outputs.add(after)
                depths[str(d) if d is not None else "Unknown"] += 1
                ers.append(len(z) / len(a0))
                counts["multi_productive_rounds"] += (
                    len({t["run"] for t in req.values() if gains[t["token"]]}) >= 2
                )
                if len(inputs) == a.limit:
                    break
        finally:
            engine.stdin.close()
            if engine.wait():
                raise RuntimeError("native worker failed")
    known = sum(v for k, v in depths.items() if k != "Unknown")
    summary = dict(
        Uin=len(inputs),
        Uout=len(outputs),
        ER=sum(ers) / len(ers),
        DEPTH=sum(int(k) * v for k, v in depths.items() if k != "Unknown") / known
        if known
        else None,
        DR=len(outputs) / len(inputs),
        depth_histogram=dict(sorted(depths.items())),
        depth_known=known,
        depth_unknown=len(inputs) - known,
        ER_max=max(ers),
        ER_min=min(ers),
        positive_by_rule=dict(sorted(rules.items())),
        positive_by_parent_count=arities,
        positive_tokens=sum(rules.values()),
        observed_rule_edges=pairs,
        counts=counts,
        prelude_sha256=hashlib.sha256(pre.encode()).hexdigest(),
    )
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
