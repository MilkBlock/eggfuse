"""Ordinary joint Cell CE with an optional terminal category in the existing readout."""

import gzip
import json

import torch
from torch import nn

from subset_model import SubsetPointer
from train_one_round import encode, tensor_rows


class CalculusPointer(SubsetPointer):
    def __init__(self, tables, rules, use_end, **dimensions):
        super().__init__(tables, rules, **dimensions)
        self.use_end = use_end
        if use_end:
            self.choose = nn.Linear(self.choose.in_features, rules + 1)

    def completion_loss(self, xs, histories, labels, terminal):
        mem = self.read_draft(self.memory(tensor_rows(xs)), histories)
        logits = mem[-1]
        if self.use_end:
            # A pending draft must be submitted and published before a global END.
            busy = torch.tensor([bool(h) for h in histories])
            logits = torch.cat(
                [logits[:, :-1], logits[:, -1:].masked_fill(busy[:, None], -torch.inf)],
                1,
            )
            mem = (*mem[:-1], logits)
        entries = [(i, *v) for i, y in enumerate(labels) for v in y]
        counts = torch.tensor([len(y) for y in labels])
        stops = torch.tensor(terminal, dtype=torch.bool)
        if any(flag and h for flag, h in zip(terminal, histories, strict=True)):
            raise ValueError("cannot end a view with pending requests")
        if not torch.equal(stops, counts == 0) or (stops.any() and not self.use_end):
            raise ValueError("unknown or unsupported label")
        loss = logits.new_zeros(())
        if entries:
            ix = torch.tensor(entries)
            loss = -(self.log_joint(mem, ix) / counts[ix[:, 0]]).sum()
        if stops.any():
            loss = loss - logits[stops].log_softmax(-1)[:, -1].sum()
        return loss / len(xs)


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
