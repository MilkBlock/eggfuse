"""Collect native, replay-verified examples for the fixed eight-rule calculus recipe."""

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

from .encoding import encode, public_frames
from .graphs import canonical, depth, native_rows, runtime_rows
from .native import receiver

ASSETS = Path(__file__).with_name("assets")
CALCULUS = ASSETS / "calculus.egg"
SCHEDULE = "(run-schedule (saturate (run)))"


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
            rows.append(
                {"table": n[0], "values": [*fields, nodes[n]], "subsumed": False}
            )
        return nodes[n]

    for root in roots:
        visit(root)
    return rows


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


def supervised_states(w, ir, run):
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
    return states, used


def produce(args):
    split, block, program, worker, *options = args
    archive = bool(options and options[0])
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
                states, used = supervised_states(w, ir, run)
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
                if archive or split != "train":
                    row.update(initial=ir, final=w["final"], entry=entry)
                if archive:
                    row["teacher_requests"] = w["requests"]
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


def build_split(
    split,
    limit,
    dataset,
    pool,
    program,
    worker,
    jobs,
    inputs,
    owners,
    card,
    archive=False,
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
        work = [
            (split, k, program, worker, archive) for k in range(block, block + jobs)
        ]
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


def collect(output, *, train=10000, validation=64, test=160, jobs=1, worker=None):
    """Generate disjoint native worlds, including original graphs and named Teacher tapes."""
    from .native import resolve_worker

    if min(train, validation, test, jobs) < 1:
        raise ValueError("All split sizes and jobs must be positive")
    worker = resolve_worker(worker)
    if not shutil.which("egglog"):
        raise FileNotFoundError(
            "Place the egglog CLI on PATH for independent graph verification"
        )
    data = Path(output).resolve() / "data"
    data.mkdir(parents=True, exist_ok=True)
    program = data / "program.json"
    config = {
        "format": 1,
        "ruleset": "calculus8",
        "splits": {"validation": validation, "test": test, "train": train},
        "program_sha256": hashlib.sha256(
            (ASSETS / "calculus.json").read_bytes()
        ).hexdigest(),
        "worker_sha256": hashlib.sha256(worker.read_bytes()).hexdigest(),
        "egglog_sha256": hashlib.sha256(
            Path(shutil.which("egglog")).read_bytes()
        ).hexdigest(),
    }
    manifest = data / "collection.json"
    # Exclusive native collection. Advisory locks are released when a process exits.
    import fcntl

    with (data / ".collection.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if manifest.exists():
            if json.loads(manifest.read_text()) != config:
                raise ValueError(
                    "Existing collection used different sizes, recipe or native tools"
                )
        elif any(p.name != Path(lock.name).name for p in data.iterdir()):
            raise FileExistsError(f"Use a fresh collection directory: {data}")
        else:
            tmp = manifest.with_suffix(".tmp")
            tmp.write_text(json.dumps(config, indent=2))
            tmp.replace(manifest)
        shutil.copyfile(ASSETS / "calculus.json", program)
        inputs, owners, card = set(), {}, {}
        with ProcessPoolExecutor(max_workers=jobs) as pool:
            for split, limit in config["splits"].items():
                build_split(
                    split,
                    limit,
                    data,
                    pool,
                    program,
                    worker,
                    jobs,
                    inputs,
                    owners,
                    card,
                    archive=True,
                )
    return data


def worlds(root, split="test"):
    """Stream archived graph examples from packaged or historical scaling shards."""
    if split not in ("train", "validation", "test"):
        raise ValueError(f"Unknown split {split}")
    paths = sorted((Path(root) / "data").glob(f"{split}-*.jsonl.gz"))
    if not paths:
        raise FileNotFoundError(f"No {split} shards in {root}/data")
    for path in paths:
        with gzip.open(path, "rt") as stream:
            for line in stream:
                yield json.loads(line)


def check_program(root):
    program = Path(root) / "data/program.json"
    if json.loads(program.read_bytes()) != json.loads(
        (ASSETS / "calculus.json").read_bytes()
    ):
        raise ValueError(
            "This release supports only the packaged eight-rule calculus Recipe"
        )
    return program


def verify(root, *, split="test", limit=None, worker=None):
    """Independently recapture and replay archived inputs and rederive the CE targets."""
    from itertools import islice

    from .native import resolve_worker

    if limit is not None and limit < 1:
        raise ValueError("limit must be positive")
    program = check_program(root)
    worker = resolve_worker(worker)
    counts = Counter()
    with (
        tempfile.TemporaryDirectory() as tmp,
        receiver(worker, program) as (fork, _),
        subprocess.Popen(
            [worker, program, Path(tmp) / "frames"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
            env={**os.environ, "EGGFUSE_REPLAY_FIELD_VALUES": "1"},
        ) as capture,
    ):
        try:
            for world in islice(worlds(root, split), limit):
                if "initial" not in world or "final" not in world:
                    raise ValueError(
                        "This shard lacks native snapshots; select an archived split"
                    )
                capture.stdin.write(json.dumps(world["initial"]) + "\n")
                capture.stdin.flush()
                replay = json.loads(capture.stdout.readline())
                for field, identifier in (("initial", "uid"), ("final", "oid")):
                    graph = runtime_rows(replay[field])
                    if hashlib.sha256(canonical(graph)).hexdigest() != world[
                        identifier
                    ] or canonical(graph, pin_boundaries=True) != canonical(
                        runtime_rows(world[field]), pin_boundaries=True
                    ):
                        raise ValueError(f"{world['uid']}: mismatched {field}")
                if (
                    "teacher_requests" in world
                    and replay["requests"] != world["teacher_requests"]
                ):
                    raise ValueError(f"{world['uid']}: mismatched Teacher tape")
                states, _ = supervised_states(replay, world["initial"], fork)
                if states != world["states"] or depth(replay) != world["depth"]:
                    raise ValueError(
                        f"{world['uid']}: mismatched states, complete targets, END or depth"
                    )
                counts.update(
                    worlds=1,
                    states=len(states),
                    complete_targets=sum(len(y) for _, y, _ in states),
                )
        finally:
            capture.stdin.close()
        if capture.wait():
            raise RuntimeError("Native recapture failed")
    return dict(counts)
