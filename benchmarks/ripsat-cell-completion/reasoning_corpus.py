"""Independently saturated calculus structures, deterministic nested prefixes and split isolation."""

import argparse
import gzip
import hashlib
import json
import os
import random
import shutil
import subprocess
import tempfile
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from calculus_public import public_frames
from check_purified import SCHEDULE
from corpus_graphs import canonical, depth, native_rows, runtime_rows
from native_receiver import receiver
from pattern_preview import CALCULUS, initial_rows, term
from public_encoding import encode


def candidates(rng):
    while True:
        x, y, z = [
            ("RipenInput", rng.randrange(i * 100000, (i + 1) * 100000))
            for i in range(3)
        ]
        order = rng.choice([3, 6, 10, 12])
        integ = rng.randrange(2)
        ops = ("Add", "Sub") if integ else ("Add", "Mul")
        body = (rng.choice(("Sin", "Cos")), x)
        for _ in range(rng.randint(1, order)):
            leaf = rng.choice([x, y, z, ("Cos", y), ("Sin", x), ("Cos", x), body])
            if rng.random() < 0.32:
                leaf = (rng.choice(ops), leaf, rng.choice([y, z, ("Sin", x)]))
            body = (
                (rng.choice(ops), body, leaf)
                if rng.randrange(2)
                else (rng.choice(ops), leaf, body)
            )
        root = ("Integral", body, x) if integ else ("Diff", x, body)
        if rng.random() < 0.10:
            root = body if rng.randrange(2) else ("Diff", x, ("Div", body, y))
        ir = initial_rows([root])
        if len(ir) <= 32:
            yield ir, term(root)


def composition_candidates(rng):
    """Co-locate integration and differentiation; some derivatives consume an integral."""
    while True:
        x = ("RipenInput", rng.randrange(100000))
        y = ("RipenInput", rng.randrange(100000, 200000))
        choices = [x, y, ("Sin", x), ("Cos", x), ("Sin", y), ("Cos", y)]

        def body(ops, choices=choices):
            expr = rng.choice(choices)
            for _ in range(rng.randint(1, 5)):
                op = rng.choice(ops)
                operand = rng.choice(choices)
                expr = (op, expr, operand) if rng.randrange(2) else (op, operand, expr)
            return expr

        integral = ("Integral", body(["Add", "Sub"]), x)
        derivand = body(["Add", "Mul"])
        if rng.randrange(2):
            root = ("Diff", x, (rng.choice(["Add", "Mul"]), derivand, integral))
        else:
            root = (rng.choice(["Add", "Sub", "Mul"]), ("Diff", x, derivand), integral)
        ir = initial_rows([root])
        if len(ir) <= 32:
            yield ir, term(root)


def produce(args):
    split, block, program, worker = args
    rng = random.Random(f"reasoning-v1/{split}/{block}")
    out = []
    pre = CALCULUS.read_text().split("\n;; Local input\n")[0]
    with tempfile.TemporaryDirectory() as td, receiver(worker, program) as (run, _):
        tmp = Path(td)
        capture = subprocess.Popen(
            [worker, program, tmp / "frames"],
            stdin=-1,
            stdout=-1,
            text=True,
            env={**os.environ, "EGGFUSE_REPLAY_FIELD_VALUES": "1"},
        )
        paths = [tmp / "base.egg"]
        paths[0].write_text(pre + "(push)\n")
        try:
            source = composition_candidates if split == "composition" else candidates
            for ir, entry in source(rng):
                capture.stdin.write(json.dumps(ir) + "\n")
                capture.stdin.flush()
                w = json.loads(capture.stdout.readline())
                counts = dict(w["credit"]["origins"])
                states = []
                prefix = []
                used = set()
                frames = list(public_frames(w["frames"]))
                for i, f in enumerate(frames):
                    tape = [t for t in w["requests"] if t["run"] == f["run"]]
                    x, refs = encode(f)
                    idx = {r: j for j, r in enumerate(refs)}
                    y = []
                    for t in tape:
                        if counts.get(t["token"], 0) <= 0:
                            continue
                        if len(tape) > 1:
                            q = run(ir, prefix + [t], through=f["run"])
                            if not dict(q["credit"]["origins"]).get(t["token"], 0):
                                continue
                        y.append(
                            [
                                t["rule"],
                                *[
                                    idx[
                                        p["address"]["token"],
                                        p["address"]["op"],
                                        p["version"],
                                    ]
                                    for p in t["parents"]
                                ],
                            ]
                        )
                        used.add(t["rule"])
                    end = i == len(frames) - 1
                    if end:
                        q = run(ir, prefix, through=i)
                        if q["final"] != w["final"] or w["changed"][-1] or y:
                            raise ValueError("uncertified END")
                    if end or y:
                        states.append([x, y, end])
                    prefix.extend(tape)
                a = runtime_rows(w["initial"])
                b = runtime_rows(w["final"])
                uid = hashlib.sha256(canonical(a)).hexdigest()
                oid = hashlib.sha256(canonical(b)).hexdigest()
                row = {
                    "uid": uid,
                    "oid": oid,
                    "n": len(a),
                    "nf": len(b),
                    "depth": depth(w),
                    "rules": sorted(used),
                    "states": states,
                }
                if split != "train":
                    row.update(initial=ir, final=w["final"], entry=entry)
                j = len(out)
                pa, pb = tmp / f"i{j}.egg", tmp / f"o{j}.egg"
                pa.write_text("(pop)\n(push)\n" + entry + "\n")
                pb.write_text(SCHEDULE)
                paths.extend((pa, pb))
                out.append(
                    (
                        row,
                        canonical(a, pin_boundaries=True),
                        canonical(b, pin_boundaries=True),
                    )
                )
                if len(out) == 32:
                    break
        finally:
            capture.stdin.close()
            if capture.wait():
                raise RuntimeError("native capture failed")
        subprocess.run(
            ["egglog", "--to-json", *paths],
            cwd=tmp,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            check=True,
            timeout=120,
        )
        verified = []
        rejected = []
        for j, (row, a, b) in enumerate(out):
            for kind, expected in (("i", a), ("o", b)):
                got = native_rows(json.loads((tmp / f"{kind}{j}.json").read_bytes()))
                if canonical(got, pin_boundaries=True) != expected:
                    rejected.append(
                        {
                            "uid": row["uid"],
                            "graph": kind,
                            "entry": paths[1 + 2 * j].read_text(),
                        }
                    )
                    break
            else:
                verified.append(row)
        if rejected:
            diag = program.parent / "disagreements"
            diag.mkdir(exist_ok=True)
            (diag / f"{split}-{block}.json").write_text(json.dumps(rejected))
    return verified


def build(old, root, worker, jobs, goal):
    dataset = root / "data"
    dataset.mkdir(exist_ok=True)
    program = dataset / "program.json"
    shutil.copyfile(old / "program.json", program)
    owners = {}
    inputs = set()
    for path in old.glob("*.jsonl.gz"):
        if path.name not in ("train.jsonl.gz", "test.jsonl.gz", "validation.jsonl.gz"):
            continue
        with gzip.open(path, "rt") as stream:
            for line in stream:
                w = json.loads(line)
                inputs.add(w["uid"])
                owners[
                    hashlib.sha256(canonical(runtime_rows(w["final"]))).hexdigest()
                ] = "previous"
    card = {}
    with ProcessPoolExecutor(max_workers=jobs) as pool:
        for split, limit in (("validation", 64), ("test", 160), ("train", goal)):
            build_split(
                split, limit, dataset, pool, program, worker, jobs, inputs, owners, card
            )


def build_split(
    split, limit, dataset, pool, program, worker, jobs, inputs, owners, card
):
    count = 0
    er = 0.0
    ds = Counter()
    sizes = Counter()
    rules = Counter()
    state_n = target_n = 0
    outputs = set()

    def accept(r):
        nonlocal count, er, state_n, target_n
        uid, oid = r["uid"], r["oid"]
        if uid in inputs or owners.get(oid, split) != split:
            return False
        inputs.add(uid)
        owners[oid] = split
        outputs.add(oid)
        count += 1
        er += r["nf"] / r["n"]
        ds[str(r["depth"])] += 1
        sizes[r["n"]] += 1
        rules[len(r["rules"])] += 1
        state_n += len(r["states"])
        target_n += sum(len(y) for _, y, _ in r["states"])
        return True

    def snapshot():
        known = count - ds["None"]
        card[f"{split}-{count}"] = {
            "Uin": count,
            "Uout": len(outputs),
            "ER": er / count,
            "DEPTH": sum(int(k) * v for k, v in ds.items() if k != "None") / known
            if known
            else None,
            "depth_hist": dict(ds),
            "initial_nodes": dict(sizes),
            "distinct_rules_per_world": dict(rules),
            "states": state_n,
            "targets": target_n,
        }
        tmp = dataset / "card.tmp"
        tmp.write_text(json.dumps(card, indent=2))
        tmp.replace(dataset / "card.json")

    block = 0
    buf = []
    # Completed shards are resumable. Uncommitted rows replay deterministically.
    for path in sorted(dataset.glob(f"{split}-*.jsonl.gz")):
        with gzip.open(path, "rt") as stream:
            for line in stream:
                if not accept(json.loads(line)):
                    raise ValueError("duplicate persisted world")
        if count in (1000, 10000, limit):
            snapshot()
    while count < limit:
        work = [(split, k, program, worker) for k in range(block, block + jobs)]
        for pack in pool.map(produce, work):
            for r in pack:
                if count >= limit or not accept(r):
                    continue
                buf.append(r)
                if len(buf) == 500 or count == limit:
                    path = dataset / f"{split}-{count:06d}.jsonl.gz"
                    tmp = path.with_suffix(".partial")
                    with gzip.open(tmp, "wt", compresslevel=2) as f:
                        for item in buf:
                            print(json.dumps(item, separators=(",", ":")), file=f)
                    tmp.replace(path)
                    buf = []
                    if count in (1000, 10000, limit) or count % 5000 == 0:
                        snapshot()
                    print(split, count, flush=True)
        block += jobs


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for k in ("old", "root", "worker"):
        p.add_argument(k, type=Path)
    p.add_argument("--jobs", type=int, default=8)
    p.add_argument("--train", type=int, default=100000)
    a = p.parse_args()
    build(a.old, a.root, a.worker, a.jobs, a.train)
