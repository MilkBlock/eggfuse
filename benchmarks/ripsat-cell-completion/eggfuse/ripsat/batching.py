"""Verified decision states and random-subset collation for PyTorch DataLoader."""

import gzip
import json
import random
from pathlib import Path

import numpy as np
import torch


def load_states(root, split="train", limit=None, shallow=False):
    """Read native decision states as a list usable with torch.utils.data.DataLoader.

    limit counts distinct input worlds. Rows contain only public observations.
    Each state also contains verified target tuples and its verified END flag.
    """
    root = Path(root)
    if limit is not None and limit < 1:
        raise ValueError("limit must be positive")
    data = []
    worlds = 0
    for path in sorted((root / "data").glob(f"{split}-*.jsonl.gz")):
        with gzip.open(path, "rt") as f:
            for line in f:
                w = json.loads(line)
                if shallow and (w["depth"] is None or w["depth"] > 3):
                    continue
                worlds += 1
                for x, y, end in w["states"]:
                    data.append(
                        (np.asarray(x, dtype=np.int32), tuple(map(tuple, y)), end)
                    )
                if worlds == limit:
                    return data
    if not data or (limit is not None and worlds < limit):
        raise ValueError(f"insufficient worlds: {worlds}/{limit}")
    return data


def prepare(data, indices, rng, history_enabled=True):
    n = max(len(data[i][0]) for i in indices)
    width = len(data[indices[0]][0][0])
    x = np.zeros((len(indices), n, width), dtype=np.int64)
    history = []
    labels = []
    ends = []
    keys = []
    for i, idx in enumerate(indices):
        rows, ys, end = data[idx]
        x[i, : len(rows)] = rows
        if bool(end) == bool(ys):
            raise ValueError("Expected verified targets or verified END for each state")
        if end:
            ends.append(i)
            continue
        ordered = list(enumerate(ys))
        rng.shuffle(ordered)
        k = rng.randrange(len(ys)) if history_enabled else 0
        history.extend((i, *v) for _, v in ordered[:k])
        for ordinal, v in ordered[k:]:
            labels.append((i, *v, len(ys) - k))
            keys.append((idx, ordinal))
    return x, history, labels, ends, keys


def batch_tensors(packed):
    """Represent full Cells as (state, rule, *parents); -1 pads shorter interfaces."""
    rows, history, labels, ends, _ = packed
    cells = [label[:-1] for label in labels]
    width = max((len(cell) for group in (cells, history) for cell in group), default=2)

    def padded(group):
        return torch.tensor(
            [(*cell, *([-1] * (width - len(cell)))) for cell in group], dtype=torch.long
        ).reshape(len(group), width)

    return {
        "rows": torch.as_tensor(rows, dtype=torch.long),
        "draft": padded(history),
        "targets": padded(cells),
        "end_states": torch.tensor(ends, dtype=torch.long),
        "weights": torch.tensor(
            [1 / row[-1] for row in labels] + [1.0] * len(ends), dtype=torch.float32
        ),
    }


def collate_cells(states):
    """DataLoader collate_fn. Python's worker RNG samples a new draft per state."""
    return batch_tensors(prepare(states, range(len(states)), random))
