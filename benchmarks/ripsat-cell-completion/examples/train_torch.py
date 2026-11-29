"""Train the reference PyTorch module with one ordinary DataLoader epoch."""

import argparse
import json
import random
from pathlib import Path

import torch
from torch.utils.data import DataLoader

from eggfuse.ripsat.batching import collate_cells, load_states
from eggfuse.ripsat.model import CalculusPointer


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--worlds", type=int, default=32)
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--seed", type=int, default=71)
    args = parser.parse_args()
    random.seed(args.seed)
    torch.manual_seed(args.seed)

    states = load_states(args.root, "train", args.worlds)
    loader = DataLoader(states, batch_size=16, shuffle=True, collate_fn=collate_cells)
    core = json.loads((args.root / "data/program.json").read_bytes())["source_core"]
    model = CalculusPointer(
        len(core["tables"]), len(core["rulesets"][0]["rules"]), use_end=True
    )
    model.to(args.device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=5e-4)
    model.train()
    for batch in loader:
        batch = {name: tensor.to(args.device) for name, tensor in batch.items()}
        weights = batch.pop("weights")
        optimizer.zero_grad(set_to_none=True)
        log_probs = model(**batch)
        loss = -(weights * log_probs).sum() / len(batch["rows"])
        loss.backward()
        optimizer.step()
    torch.save(model.state_dict(), args.output)


if __name__ == "__main__":
    main()
