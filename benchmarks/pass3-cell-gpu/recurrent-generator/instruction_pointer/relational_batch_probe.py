"""Measure sampling noise with frozen weights and nested, stratified native-state batches."""

import json
import math
import os
import random
from collections import defaultdict
from pathlib import Path

import numpy as np
import torch

from partner_index_worlds import args
from relational_cell import RelationalCell
from relational_corpus import directory
from relational_train import Data


@torch.no_grad()
def probe(a):
    torch.set_num_threads(1)
    path = Path(os.environ["RC_PROBE_CHECKPOINT"])
    checkpoint = torch.load(path, weights_only=True)
    net = RelationalCell(checkpoint["width"], checkpoint["depth"])
    net.load_state_dict(checkpoint["model"])
    net.eval()
    rng = random.Random(417)
    data = Data(a, 0)
    strata = {i: k for k, ids in data.groups.items() for i in ids}
    batches = {16: [], 32: [], 64: []}
    for _ in range(40):
        selected = defaultdict(list)
        for i in data.batch(rng, 64):
            selected[strata[i]].append(i)
        chunks = []
        for idx in range(4):
            ids = [i for group in selected.values() for i in group[idx::4]]
            assert len(ids) == 16
            items, targets, entropy = [], [], []
            for i in ids:
                _, cid, state, labels, _ = data.rows["train"][i]
                items.append((data.graph(cid), state))
                targets.append(rng.sample(labels, min(32, len(labels))))
                entropy.append(math.log(len(labels)))
            ce = [-float(lp.mean()) for lp in net.complete(items, targets)]
            chunks.append((np.mean(ce), np.mean(entropy), sum(map(len, targets))))
        for b in batches:
            n = b // 16
            for j in range(0, 4, n):
                values = chunks[j : j + n]
                batches[b].append(
                    [np.mean([v[k] for v in values]) for k in (0, 1)]
                    + [sum(v[2] for v in values)]
                )
    summary = {}
    for b, rows in batches.items():
        ce, h, tokens = np.array(rows).T
        summary[b] = dict(
            n=len(rows),
            ce=ce.mean(),
            sd=ce.std(ddof=1),
            gap_sd=(ce - h).std(ddof=1),
            corr=np.corrcoef(ce, h)[0, 1],
            p10=np.quantile(ce, 0.1),
            p90=np.quantile(ce, 0.9),
            target_tokens=tokens.mean(),
        )
    result = dict(
        checkpoint=str(path),
        sample_seed=417,
        frozen=True,
        new_training_tokens=0,
        blocks=40,
        validation_used=False,
        groups=batches,
        summary=summary,
    )
    (directory(a) / "batch-probe.json").write_text(json.dumps(result))
    print(json.dumps(summary), flush=True)


if __name__ == "__main__":
    probe(args())
