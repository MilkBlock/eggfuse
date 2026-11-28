"""Native, training-only replays with observable decision boundaries inside older Submit batches."""

import gzip
import hashlib
import json
import os
import pickle
import sqlite3
import subprocess
from pathlib import Path

import torch

from binding_egg import unpack
from ccp_v01 import Client
from cell_kv_runtime import Instances
from credit_scale_buffer import submit
from discrete_draft import Cell
from int_parameters import digest
from joint_cell_replay import target
from partner_index_worlds import args
from prefix_train import make
from relational_corpus import directory
from rule_publication import publication_observer, read_rule_frame
from scaling_archive import Archive, load


def connect(path):
    db = sqlite3.connect(path, timeout=60)
    db.executescript("""
        CREATE TABLE IF NOT EXISTS tape(
            path TEXT PRIMARY KEY, sha TEXT NOT NULL, program TEXT NOT NULL,
            catalog TEXT NOT NULL, payload BLOB NOT NULL);
        CREATE TABLE IF NOT EXISTS prefix(
            identity TEXT PRIMARY KEY, path TEXT NOT NULL, frame INTEGER NOT NULL,
            cut INTEGER NOT NULL, token BLOB NOT NULL, ops INTEGER NOT NULL);
    """)
    return db


def replay(a, bank, item):
    path = bank.root / item["path"]
    if hashlib.sha256(path.read_bytes()).hexdigest() != item["sha"]:
        raise ValueError(f"changed source tape {path}")
    tape = load(path)
    family = Path(item["path"]).parts[0]
    world = bank.world(family, tape["idx"], item["program"])
    catalog = digest((world.prog["recipe"], world.layouts))
    origins = dict(tape["origins"])
    mem = Instances(world, True)
    publications = iter(tape["scheduler"])
    events = iter(tape["events"])
    frames, examples = [], []
    history = hashlib.sha256()
    cmd = [
        a.runtime_binary,
        "online-ccp-v0.1",
        world.dir / "program.json",
        "-",
        "audit",
        "--ept-origins",
    ]
    with (
        publication_observer(True) as (reader, _, env),
        subprocess.Popen(
            cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=env
        ) as proc,
    ):
        client = Client(proc, 512, item["program"])
        try:
            for line in iter(proc.stdout.readline, b""):
                f = json.loads(line)
                if "role" in f:
                    break
                unpack(proc.stdout, f)
                observed = reader.readline()
                if json.loads(observed) != next(publications):
                    raise ValueError(
                        "rule publication changed across transaction regrouping"
                    )
                if f.get("final_publication"):
                    continue
                event = next(events)
                if any(f[k] != v for k, v in event["frame"].items()):
                    raise ValueError(
                        "native public frame differs from the archived execution"
                    )
                from io import StringIO

                f["rule_state"], f["check_dirty"] = read_rule_frame(
                    StringIO(observed), f
                )
                client.run, client.epoch = f["run"], f["epoch"]
                mem.update(f)
                state = mem.snapshot(world, f)
                del state["request_receipts"]
                frame_key = digest((item["program"], catalog, state))
                frames.append(state)
                for source, response in (
                    ("generated", "response"),
                    ("assisted", "assisted_response"),
                ):
                    names, replies = event[source], event[response]
                    i = 0
                    while i < len(names):
                        # Offline only. Make each credited request a singleton to observe
                        # its own exact pre-Submit state. Other requests retain their order.
                        end = i + 1
                        gain = origins.get(replies[i][0], 0)
                        if not gain:
                            while end < min(i + 128, len(names)) and not origins.get(
                                replies[end][0], 0
                            ):
                                end += 1
                        chunk = [target(t) for t in names[i:end]]
                        receipt = submit(client, [Cell(*t) for t in chunk], 128)
                        if receipt != replies[i:end]:
                            raise ValueError(
                                "regrouping changed a signed native receipt"
                            )
                        if gain > 0 and i and receipt[0][1] == 0:
                            key = digest((frame_key, history.hexdigest()))
                            examples.append(
                                (
                                    key,
                                    item["path"],
                                    len(frames) - 1,
                                    len(mem.receipts),
                                    pickle.dumps(chunk[0], protocol=5),
                                    gain,
                                )
                            )
                        for (tid, refs), reply in zip(chunk, receipt, strict=True):
                            mem.acknowledge(client, tid, refs, reply)
                            history.update(
                                json.dumps(
                                    mem.receipts[-1], separators=(",", ":")
                                ).encode()
                                + b"\n"
                            )
                            if reply[1] == 0:
                                mem.begin(reply[0], tid, refs)
                        i = end
                client.seal()
            if (
                proc.wait()
                or next(publications, None) is not None
                or next(events, None) is not None
            ):
                raise ValueError("incomplete native prefix replay")
            if (
                f["state_sha"] != tape["terminal"]
                or dict(f["ept"]["origins"]) != origins
            ):
                raise ValueError("terminal graph or signed gains changed")
        finally:
            client.close()
    payload = gzip.compress(
        pickle.dumps((frames, mem.receipts), protocol=5), compresslevel=1
    )
    return catalog, payload, examples


def collect(a):
    torch.set_num_threads(1)
    bank = Archive(a, make(a, "rel").actor)
    out = directory(a)
    db = connect(out / "prefixes.sqlite")
    manifest = a.out / "full-ce-scaling/archive.jsonl"
    eligible = [json.loads(line) for line in manifest.read_text().splitlines()]
    # Deterministic interleaving across programs before choosing the nested data scale.
    eligible.sort(key=lambda item: digest(item["path"]))
    cap = int(os.getenv("RC_PREFIX_STATES", "100000"))
    count = db.execute("SELECT count(*) FROM prefix").fetchone()[0]
    for item in eligible:
        if count >= cap:
            break
        if db.execute("SELECT 1 FROM tape WHERE path=?", (item["path"],)).fetchone():
            continue
        catalog, payload, rows = replay(a, bank, item)
        with db:
            db.execute(
                "INSERT INTO tape VALUES(?,?,?,?,?)",
                (item["path"], item["sha"], item["program"], catalog, payload),
            )
            before = db.total_changes
            db.executemany("INSERT OR IGNORE INTO prefix VALUES(?,?,?,?,?,?)", rows)
            count += db.total_changes - before
        print(item["path"], "verified distinct prefix states", count, flush=True)
    db.close()


if __name__ == "__main__":
    collect(args())
