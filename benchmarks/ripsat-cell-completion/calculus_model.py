"""Ordinary joint Cell CE with an optional terminal category in the existing readout."""

from eggfuse.ripsat.model import CalculusPointer as CalculusPointer

import gzip
import json


from train_one_round import encode


def samples(root, split, use_end):
    items = []
    with gzip.open(root / f"{split}.jsonl.gz", "rt") as src:
        for line in src:
            w = json.loads(line)
            for s in w["states"]:
                if not s["targets"] and not (use_end and s["end"]):
                    continue
                x, refs = encode(s["frame"])
                ix = {r: i for i, r in enumerate(refs)}
                labels = [
                    (
                        t["rule"],
                        *[
                            ix[p["address"]["token"], p["address"]["op"], p["version"]]
                            for p in t["parents"]
                        ],
                    )
                    for t in s["targets"]
                ]
                if any(len(t) != 3 for t in labels) or len(set(labels)) != len(labels):
                    raise ValueError("unexpected calculus target")
                items.append(((w["uid"], s["frame"]["run"]), x, labels, s["end"]))
    return items


def batch(data, rng, history):
    xs, hs, ys, ends = [], [], [], []
    for _, x, y, end in data:
        tokens = y.copy()
        rng.shuffle(tokens)
        k = rng.randrange(len(y)) if history and y else 0
        xs.append(x)
        hs.append(tokens[:k])
        ys.append(tokens[k:])
        ends.append(end)
    return xs, hs, ys, ends
