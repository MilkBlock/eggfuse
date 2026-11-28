"""Attach exact reproducible native inputs to compact training rows without storing duplicate frames."""

import argparse
import gzip
import hashlib
import itertools
import json
import os
import random
import subprocess
import tempfile
from pathlib import Path

from calculus_public import public_frames
from corpus_graphs import canonical, runtime_rows
from public_encoding import encode
from reasoning_corpus import candidates


def trace(program, worker, ir, fname):
    return json.loads(
        subprocess.check_output(
            [worker, program, fname],
            input=json.dumps(ir) + "\n",
            text=True,
            env={**os.environ, "EGGFUSE_REPLAY_FIELD_VALUES": "1"},
        )
    )


def attach(root, worker):
    data = root / "data"
    shards = sorted(data.glob("train-*.jsonl.gz"))
    if not shards or shards[-1].name != "train-100000.jsonl.gz":
        raise ValueError("dataset incomplete")
    rejected = {
        f.stem: {
            v["entry"].removeprefix("(pop)\n(push)\n").strip()
            for v in json.loads(f.read_bytes())
        }
        for f in (data / "disagreements").glob("train-*.json")
    }

    def entries():
        for block in itertools.count():
            gen = candidates(random.Random(f"reasoning-v1/train/{block}"))
            for ordinal, (ir, entry) in enumerate(itertools.islice(gen, 32)):
                if entry in rejected.get(f"train-{block}", ()):
                    continue
                uid = hashlib.sha256(canonical(runtime_rows(ir))).hexdigest()
                yield uid, ir, entry, block, ordinal

    gen = entries()
    count = verified = 0
    with (
        tempfile.TemporaryDirectory() as td,
        gzip.open(root / "training-origins.jsonl.gz", "wt", compresslevel=3) as dst,
    ):
        for path in shards:
            with gzip.open(path, "rt") as src:
                for i, line in enumerate(src):
                    w = json.loads(line)
                    while True:
                        uid, ir, entry, block, ordinal = next(gen)
                        if block > 30000:
                            raise ValueError("origin not found")
                        if uid == w["uid"]:
                            break
                    if i == 0:
                        native = trace(
                            data / "program.json", worker, ir, Path(td) / "frames"
                        )
                        if (
                            hashlib.sha256(
                                canonical(runtime_rows(native["final"]))
                            ).hexdigest()
                            != w["oid"]
                        ):
                            raise ValueError("wrong closure")
                        # Native rows and reference order should match archived state features.
                        states = [
                            encode(frame)[0]
                            for frame in public_frames(native["frames"])
                        ]
                        if not all(x in states for x, _, _ in w["states"]):
                            raise ValueError("wrong concrete entry")
                        verified += 1
                    print(
                        json.dumps([uid, block, ordinal, entry], separators=(",", ":")),
                        file=dst,
                    )
                    count += 1
    (root / "origins.json").write_text(
        json.dumps({"matched": count, "replayed_shard_heads": verified}, indent=2)
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for key in ("root", "worker"):
        p.add_argument(key, type=Path)
    a = p.parse_args()
    attach(a.root, a.worker)
