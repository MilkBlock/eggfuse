"""Build a replayable corpus of native Math Teacher completions on external storage."""

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import gzip
import hashlib
import json
import os
from pathlib import Path
import random
import sqlite3
import subprocess
import tempfile
import time

from check_purified import FILE, SHA, SCHEDULE
from corpus_graphs import Donor, canonical, depth, native_rows, runtime_rows

# Split original benchmark expressions before sampling. Deduplicate both graph
# endpoints across partitions in the coordinator; validation/test are built first.
FAMILIES = {"train": [2, 4, 0, 1], "validation": [5], "test": [3, 6]}


def pack(x):
    return json.dumps(x, separators=(",", ":")).encode()


def worker_init(out, worker, program, scratch):
    global donors, proc, tmp, prefix
    donors = {
        i: Donor(json.loads((Path(out) / "donors" / f"donor-{i}.json").read_bytes()))
        for i in range(7)
    }
    tmp = tempfile.TemporaryDirectory(dir=scratch)
    proc = subprocess.Popen(
        [worker, program, Path(tmp.name) / "memory.jsonl"],
        stdin=-1,
        stdout=-1,
        env={**os.environ, "EGGFUSE_REPLAY_FIELD_VALUES": "1"},
    )
    prefix = FILE.read_text().split("\n;; Local input\n")[0]
    if hashlib.sha256(prefix.encode()).hexdigest() != SHA:
        raise ValueError("unexpected purified rules")


def produce(job):
    split, block, attempts = job
    rng = random.Random(f"purified-v1/{split}/{block}")
    packets, stats, cache = [], Counter(), set()
    for attempt in range(attempts):
        donor = rng.choices(
            FAMILIES[split], [55, 42, 1, 2] if split == "train" else None
        )[0]
        sliced = donors[donor].slice(rng)
        if sliced is None:
            stats["slice_outside_entry_domain"] += 1
            continue
        rows, egg, selected = sliced
        ik = canonical(runtime_rows(rows))
        if ik in cache:
            stats["local_duplicate"] += 1
            continue
        cache.add(ik)
        proc.stdin.write(pack(rows) + b"\n")
        proc.stdin.flush()
        result = json.loads(proc.stdout.readline())
        actual = runtime_rows(result["initial"])
        if canonical(actual) != ik:
            raise ValueError("native input differs from extracted graph")
        final = runtime_rows(result["final"])
        ok = canonical(final)
        # Separate original egglog run of this exact self-contained .egg, with
        # full structural equality, not only row count or extracted term equality.
        src = Path(tmp.name) / "entry.egg"
        src.write_text(prefix + egg + "\n" + SCHEDULE + "\n")
        rp = src.with_suffix(".report")
        subprocess.run(
            [
                "egglog",
                "--to-json",
                "--max-calls-per-function",
                "100000",
                "--save-report",
                rp,
                src,
            ],
            cwd=tmp.name,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            timeout=15,
            check=True,
        )
        updates = json.loads(rp.read_bytes())["iterations"]
        if updates[-1]["rule_set_report"]["changed"]:
            raise ValueError("egglog did not reach a fixed point")
        if (
            canonical(native_rows(json.loads(src.with_suffix(".json").read_bytes())))
            != ok
        ):
            raise ValueError("cross-engine final closure differs")
        gains = dict(result["credit"]["origins"])
        useful = sum(gains[t["token"]] > 0 for t in result["requests"])
        dep = depth(result)
        result.update(
            split=split,
            donor=donor,
            source_rows=selected,
            entry=egg,
            input_id=hashlib.sha256(ik).hexdigest(),
            output_id=hashlib.sha256(ok).hexdigest(),
            positive_tokens=useful,
            depth=dep,
        )
        packets.append(
            (
                ik,
                ok,
                donor,
                len(actual),
                len(final),
                dep,
                useful,
                len(result["requests"]),
                gzip.compress(pack(result) + b"\n", compresslevel=1, mtime=0),
            )
        )
        stats["native_pairs"] += 1
    return packets, stats


def main():
    p = argparse.ArgumentParser()
    for key in ("out", "scratch", "worker", "program"):
        p.add_argument("--" + key, type=Path, required=True)
    p.add_argument("--target", type=int, default=1000000)
    p.add_argument("--jobs", type=int, default=8)
    p.add_argument(
        "--holdout",
        type=int,
        default=256,
        help="distinct entries per evaluation partition",
    )
    p.add_argument("--attempts", type=int, default=32)
    a = p.parse_args()
    out = a.out.resolve()
    out.mkdir(exist_ok=True, parents=True)
    db = sqlite3.connect(out / "index.sqlite3")
    db.executescript("""
      CREATE TABLE IF NOT EXISTS outputs(k BLOB PRIMARY KEY, split TEXT);
      CREATE TABLE IF NOT EXISTS worlds(k BLOB PRIMARY KEY, output BLOB, split TEXT, donor INT,
        ni INT, nf INT, depth INT, positive INT, issued INT, shard TEXT, offset INT, length INT);
      CREATE TABLE IF NOT EXISTS progress(split TEXT PRIMARY KEY, block INT, counters TEXT);
    """)
    args = (
        str(out),
        str(a.worker.resolve()),
        str(a.program.resolve()),
        str(a.scratch.resolve()),
    )
    with ProcessPoolExecutor(
        max_workers=a.jobs, initializer=worker_init, initargs=args
    ) as pool:
        for split in ["test", "validation", "train"]:
            block, counters = db.execute(
                "SELECT block,counters FROM progress WHERE split=?", (split,)
            ).fetchone() or (0, "{}")
            counts = Counter(json.loads(counters))
            worlds, positive = db.execute(
                "SELECT COUNT(*),COALESCE(SUM(positive),0) FROM worlds WHERE split=?",
                (split,),
            ).fetchone()
            while positive < a.target if split == "train" else worlds < a.holdout:
                blocks = list(range(block, block + a.jobs))
                shard = f"{split}-{block:07}.jsonl.gz"
                temp = out / (shard + ".tmp")
                with temp.open("wb") as fp:
                    for packets, stats in pool.map(
                        produce, [(split, b, a.attempts) for b in blocks]
                    ):
                        counts.update(stats)
                        for ik, ok, donor, ni, nf, dep, u, n, blob in packets:
                            if (
                                positive >= a.target
                                if split == "train"
                                else worlds >= a.holdout
                            ):
                                continue
                            existing = db.execute(
                                "SELECT output FROM worlds WHERE k=?", (ik,)
                            ).fetchone()
                            if existing:
                                if existing[0] != ok:
                                    raise ValueError(
                                        "same canonical input, conflicting native closure"
                                    )
                                counts["duplicate_input"] += 1
                                continue
                            v = db.execute(
                                "SELECT split FROM outputs WHERE k=?", (ok,)
                            ).fetchone()
                            if v and v[0] != split:
                                counts["heldout_closure"] += 1
                                continue
                            db.execute(
                                "INSERT OR IGNORE INTO outputs VALUES(?,?)", (ok, split)
                            )
                            db.execute(
                                "INSERT INTO worlds VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                                (
                                    ik,
                                    ok,
                                    split,
                                    donor,
                                    ni,
                                    nf,
                                    dep,
                                    u,
                                    n,
                                    shard,
                                    fp.tell(),
                                    len(blob),
                                ),
                            )
                            fp.write(blob)
                            positive += u
                            worlds += 1
                    fp.flush()
                    os.fsync(fp.fileno())
                os.replace(temp, out / shard)
                block = blocks[-1] + 1
                db.execute(
                    "INSERT OR REPLACE INTO progress VALUES(?,?,?)",
                    (split, block, json.dumps(counts)),
                )
                db.commit()
                print(split, block, worlds, positive, round(time.time()), flush=True)
    db.close()


if __name__ == "__main__":
    main()
