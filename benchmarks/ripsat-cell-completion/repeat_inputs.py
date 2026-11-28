"""Prepare public, matched initial frames. Teacher endpoints only go to the offline scorer."""

import argparse
import json
from pathlib import Path

from corpus_graphs import Donor
from corpus_reader import worlds
from native_receiver import receiver


def prepare(corpus, out, worker):
    donors = {
        i: Donor(json.loads((corpus / f"donors/donor-{i}.json").read_bytes()))
        for i in (3, 6)
    }
    entries = []
    with receiver(worker, corpus / "recipe/program.json") as (run, frames):
        for w in worlds(corpus, "test"):
            ir, entry, _ = donors[w["donor"]].materialize(w["source_rows"])
            run(ir, [])
            with frames.open() as f:
                frame = json.loads(f.readline())
            if frame != w["frames"][0] or entry != w["entry"]:
                raise ValueError("public inference state differs from corpus")
            entries.append(dict(uid=w["input_id"], initial=ir, frame=frame))
    out.write_text(json.dumps(entries) + "\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for k in ("corpus", "output", "worker"):
        p.add_argument(k, type=Path)
    a = p.parse_args()
    prepare(a.corpus, a.output, a.worker)
