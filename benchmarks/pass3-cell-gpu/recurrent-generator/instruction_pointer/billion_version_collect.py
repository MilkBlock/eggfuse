"""Continue singleton production in a new namespace after a verified toolchain change."""
import argparse
import fcntl
import hashlib
import json
import os
import platform
import shutil
import sys
import time
import zipfile
from pathlib import Path

import numpy
import torch
import billion_cell_corpus as corpus
from billion_version_replay import collection_config, controls, load_policy


def publish_json(path, value):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(value, indent=2) + "\n")
    temp.replace(path)


def immutable_json(path, value):
    if path.exists():
        if json.loads(path.read_text()) != value:
            raise ValueError(f"immutable input changed: {path.name}")
    else:
        publish_json(path, value)


def shard(root, number):
    return root / f"shard-{number:08d}.zip"


def check_parent_tail(a):
    if shard(a.parent, a.parent_last_shard + 1).exists():
        raise ValueError("parent advanced beyond the pinned cutoff; reconcile its indices before collecting")


def read_parent(a):
    check_parent_tail(a)
    history = hashlib.sha256()
    seen = set()
    standalone = 0
    for index in range(a.parent_last_shard + 1):
        path = shard(a.parent, index)
        with zipfile.ZipFile(path) as z:
            raw = z.read("manifest.json")
            part = json.loads(raw)
        history.update(hashlib.sha256(raw).digest())
        if part["config"]["page"] != 1:
            corpus.audit_legacy(part, path)
        for w in part["worlds"]:
            if w["index"] != len(seen) or w["program"] in seen:
                raise ValueError("duplicate program or gap in parent")
            seen.add(w["program"])
            standalone += w["standalone"]
    progress = json.loads((a.parent / "progress.json").read_text())
    if (progress["shards"], progress["programs"], progress["standalone_from_page_start_verified"]) != (
        a.parent_last_shard + 1, len(seen), standalone
    ):
        raise ValueError("archived progress and committed parent manifests disagree")
    return seen, dict(parent_directory=str(a.parent), parent_last_shard=a.parent_last_shard,
                      parent_programs=len(seen), parent_standalone=standalone,
                      parent_manifest_chain_sha256=history.hexdigest(),
                      parent_tip_archive_sha256=corpus.sha(path.read_bytes()))


def add_counts(a, inventory, seen, part, path):
    for w in part["worlds"]:
        if w["index"] != len(seen) or w["program"] in seen:
            raise ValueError("program identity repeated or world indices are not consecutive")
        seen.add(w["program"])
    inventory.add(part, path)


def checkpoint(a, inventory, lineage, started):
    inherited = lineage["parent_standalone"]
    count = inventory.totals["standalone"]
    record = dict(parent_standalone=inherited, new_version_standalone=count,
                  combined_verified=inherited + count, goal=a.goal, new_version_issued=inventory.totals["issued"],
                  new_version_signed_ops=inventory.totals["signed_ops"], family_worlds=dict(inventory.families),
                  behavior_worlds=dict(inventory.policies), standalone_by_family=dict(inventory.by_family),
                  standalone_by_issuing_policy=dict(inventory.verified_by_source), new_version_shards=inventory.shards,
                  new_version_programs=len(inventory.programs), new_version_catalogs=len(inventory.catalogs),
                  next_world=lineage["parent_programs"] + len(inventory.programs),
                  process_pid=os.getpid(), process_wall_seconds=time.monotonic()-started,
                  committed_collection_seconds=inventory.elapsed, free_bytes=shutil.disk_usage(a.out).free)
    publish_json(a.out / "progress.json", record)
    print(json.dumps(record), flush=True)


def produce(a, fixed, lineage, seen):
    static = collection_config(a, fixed)
    config = dict(static, series="native-singleton-continuation-v2",
                  lineage_sha=corpus.sha((a.out / "lineage.json").read_bytes()))
    inventory = corpus.Inventory()
    for path in sorted(a.out.glob("shard-*.zip")):
        if path != shard(a.out, a.parent_last_shard+1+inventory.shards):
            raise ValueError("gap in the versioned archive sequence")
        with zipfile.ZipFile(path) as z:
            part = json.loads(z.read("manifest.json"))
        if part["config"] != config:
            raise ValueError("incompatible shard in this continuation")
        add_counts(a, inventory, seen, part, path)
    started = time.monotonic()
    checkpoint(a, inventory, lineage, started)
    while lineage["parent_standalone"] + inventory.totals["standalone"] < a.goal:
        if (a.out / "stop-after-shard").exists():
            return
        check_parent_tail(a)
        rows = []
        tick = time.monotonic()
        partial = a.out / "shard-partial.tmp"
        with zipfile.ZipFile(partial, "w", compression=zipfile.ZIP_STORED) as z:
            for offset in range(a.shard_worlds):
                corpus.storage(a)
                index = len(seen) + offset
                blob, meta = corpus.collect(a, index, fixed)
                if meta["program"] in seen or any(m["program"] == meta["program"] for m in rows):
                    raise ValueError("new program duplicates a committed world")
                z.writestr(f"{index}.zst", blob)
                rows.append(dict(meta, sha=corpus.sha(blob)))
                if lineage["parent_standalone"] + inventory.totals["standalone"] + sum(
                        row["standalone"] for row in rows) >= a.goal:
                    break
            part = dict(config=config, seconds=time.monotonic()-tick, worlds=rows)
            z.writestr("manifest.json", json.dumps(part))
        with zipfile.ZipFile(partial) as z:
            if z.testzip():
                raise ValueError("CRC acceptance failed")
        check_parent_tail(a)
        destination = shard(a.out, a.parent_last_shard+1+inventory.shards)
        if destination.exists():
            raise ValueError("refusing to overwrite an existing shard")
        partial.replace(destination)
        add_counts(a, inventory, seen, part, destination)
        checkpoint(a, inventory, lineage, started)


def run(a):
    a.parent, a.out = a.parent.resolve(strict=True), a.out.resolve()
    if a.out.parent != a.parent.parent or a.out == a.parent:
        raise ValueError("parent and new version must be distinct sibling directories")
    if a.shard_worlds < 1 or a.reserve_gib < 24 or a.goal < 1 or a.parent_last_shard < 0:
        raise ValueError("invalid shard, reserve, anchor or goal")
    a.page, a.scratch = 1, a.out / "scratch"
    corpus.storage(a)
    a.out.mkdir(exist_ok=True)
    a.scratch.mkdir(exist_ok=True)
    with (a.out / "writer.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        seen, lineage = read_parent(a)
        parentsplit = (a.parent / "split.json").read_bytes()
        fixed = json.loads(parentsplit)
        split_path = a.out / "split.json"
        if split_path.exists() and split_path.read_bytes() != parentsplit:
            raise ValueError("archived split changed")
        if not split_path.exists():
            split_path.write_bytes(parentsplit)
        load_policy(a)
        parity = controls(a, shard(a.parent, a.parent_last_shard), fixed)
        immutable_json(a.out / "parity.json", parity)
        lineage.update(candidate=parity["candidate"], parent_config=parity["parent"],
                       python=sys.version.split()[0], torch=torch.__version__, numpy=numpy.__version__,
                       machine=platform.machine(), original_collector_sha=corpus.sha(Path(corpus.__file__).read_bytes()),
                       parent_split_bytes_sha=corpus.sha(parentsplit))
        immutable_json(a.out / "lineage.json", lineage)
        (a.out / "producer.pid").write_text(str(os.getpid()) + "\n")
        produce(a, fixed, lineage, seen)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("parent", "out", "compiler", "runtime", "weights"):
        p.add_argument(f"--{name}", required=True, type=Path)
    p.add_argument("--parent-last-shard", required=True, type=int)
    p.add_argument("--shard-worlds", default=64, type=int)
    p.add_argument("--reserve-gib", default=24, type=int)
    p.add_argument("--goal", default=10**9, type=int)
    run(p.parse_args())
