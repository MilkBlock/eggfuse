"""Offline native forks for targets sharing one immutable, public decision frame."""

import argparse
import gzip
import json
import random
from collections import Counter
from pathlib import Path

from corpus_graphs import Donor, canonical, runtime_rows
from corpus_reader import worlds
from native_receiver import receiver


def prepare(corpus, out, worker, train_limit):
    donors = {
        int(p.stem.split("-")[1]): Donor(json.loads(p.read_bytes()))
        for p in (corpus / "donors").glob("donor-*.json")
    }
    stats = {}
    with receiver(worker, corpus / "recipe/program.json") as (run, _):
        for split in ("test", "validation", "train"):
            counts = Counter()
            with gzip.open(out / f"{split}.jsonl.gz", "wt") as stream:
                for w in worlds(corpus, split):
                    counts["worlds"] += 1
                    gains = dict(w["credit"]["origins"])
                    named = [r for r in w["requests"] if gains.get(r["token"], 0)]
                    frame = w["frames"][0]
                    if any(r["run"] != frame["run"] for r in named):
                        raise ValueError("target outside decision window")
                    initial, entry, _ = donors[w["donor"]].materialize(w["source_rows"])
                    if entry != w["entry"]:
                        raise ValueError("different donor entry")
                    verified = []
                    for request in named:
                        q = run(initial, [dict(request, token=1)])
                        if (
                            not q["unused"]
                            and dict(q["credit"]["origins"]).get(1, 0) > 0
                        ):
                            verified.append(request)
                        else:
                            counts["unverified_single"] += 1
                    tape = verified.copy()
                    random.Random(w["input_id"]).shuffle(tape)
                    q = run(initial, [dict(r, token=i) for i, r in enumerate(tape, 1)])
                    credited = dict(q["credit"]["origins"])
                    together = not q["unused"] and all(
                        credited.get(i, 0) > 0 for i in range(1, len(tape) + 1)
                    )
                    equal = q["final"] == w["final"] or canonical(
                        runtime_rows(q["final"]), pin_boundaries=True
                    ) == canonical(runtime_rows(w["final"]), pin_boundaries=True)
                    counts["incomplete_replay"] += int(not equal)
                    counts["nonadditive_tape"] += int(not together)
                    if not together:
                        verified = []
                    counts["verified_targets"] += len(verified)
                    counts["productive_states"] += bool(verified)
                    print(
                        json.dumps(
                            {"uid": w["input_id"], "frame": frame, "targets": verified}
                        ),
                        file=stream,
                    )
                    if split == "train" and counts["productive_states"] >= train_limit:
                        break
            stats[split] = counts
            print(split, counts, flush=True)
    (out / "verification.json").write_text(json.dumps(stats, indent=2))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for name in ("corpus", "out", "worker"):
        p.add_argument(name, type=Path)
    p.add_argument("--states", type=int, default=4096)
    args = p.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    prepare(args.corpus, args.out, args.worker, args.states)
