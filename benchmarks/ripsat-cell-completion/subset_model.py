"""Full-token set completion in one published view. Only draft incidences cross draws."""

from eggfuse.ripsat.model import SubsetPointer as SubsetPointer

import gzip
import json


from train_one_round import encode


def load_examples(path):
    data = []
    with gzip.open(path, "rt") as stream:
        for line in stream:
            row = json.loads(line)
            x, refs = encode(row["frame"])
            if len(set(refs)) != len(refs):
                raise ValueError("ambiguous public address")
            loc = {ref: i for i, ref in enumerate(refs)}
            labels = []
            for req in row["targets"]:
                parents = [
                    loc[p["address"]["token"], p["address"]["op"], p["version"]]
                    for p in req["parents"]
                ]
                a, b = parents if len(parents) == 2 else (parents[0], -1)
                labels.append((req["rule"], a, b))
            if len(set(labels)) != len(labels):
                raise ValueError("duplicate named teacher target")
            data.append((row["uid"], x, labels))
    return data
