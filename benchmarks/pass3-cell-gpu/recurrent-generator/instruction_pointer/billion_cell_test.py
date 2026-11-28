"""Exercise the public loader against native artifacts without updating any model."""

import argparse
import hashlib
import json
import random
from pathlib import Path

import torch

from billion_cell_dataset import ShardDataset
from relational_cell import RecipeGraph, RelationalCell


def audit(root, weights):
    torch.set_num_threads(1)
    rng = random.Random(9047)
    dataset = ShardDataset(root)
    picks = rng.sample(range(dataset.count), 12)
    items = dataset.batch([*picks, picks[0]])
    if items[0][0] != items[-1][0] or items[0][2:] != items[-1][2:]:
        raise ValueError("duplicate fetch changed public observation or supervision")
    snap = torch.load(weights, weights_only=True, map_location="cpu")
    net = RelationalCell(snap["width"], snap["depth"])
    net.load_state_dict(snap["model"])
    net.eval()
    graphs = {}
    rows = []
    targets = []
    for program, w, state, labels in items:
        if program not in graphs:
            graphs[program] = RecipeGraph(w.prog, w.layouts, w.roles)
        rows.append((graphs[program], state))
        targets.append(labels)
    with torch.inference_mode():
        lp = net.complete(rows, targets)
    if not all(torch.isfinite(x).all() for x in lp):
        raise ValueError(
            "saved native positive has zero support in the existing decoder"
        )
    r = dict(
        strict_targets_in_immutable_shards=dataset.count,
        distinct_checked=len(picks),
        test_read_seed=9047,
        shuffled_ragged_batch=len(items),
        weights_sha=hashlib.sha256(weights.read_bytes()).hexdigest(),
        parameters=sum(p.numel() for p in net.parameters()),
        optimizer_exposure=0,
        training_seconds=0,
        minimum_logprob=min(float(x.min()) for x in lp),
        maximum_logprob=max(float(x.max()) for x in lp),
    )
    (root / "loader-check.json").write_text(json.dumps(r, indent=2))
    print(r)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    p.add_argument("weights", type=Path)
    a = p.parse_args()
    audit(a.root, a.weights)
