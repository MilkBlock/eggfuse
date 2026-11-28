"""Teacher-window calibration, scored after weights are frozen."""

import argparse
import json
from collections import defaultdict
from pathlib import Path

import torch

from calculus_model import CalculusPointer, samples
from train_one_round import tensor_rows


@torch.inference_mode()
def probe(root):
    c = json.loads((root / "program.json").read_text())["source_core"]
    data = samples(root, "test", True)
    torch.set_num_threads(1)
    report = {}
    for directory in sorted(root.glob("subset-end-*")):
        model = CalculusPointer(len(c["tables"]), 8, True).eval()
        model.load_state_dict(torch.load(directory / "weights.pt", weights_only=True))
        groups = defaultdict(list)
        for (_, run), x, labels, end in data:
            mem = model.memory(tensor_rows([x]))
            pe = float(mem[-1][0].softmax(0)[-1])
            mass = (
                0.0
                if end
                else float(
                    model.log_joint(mem, torch.tensor([(0, *y) for y in labels]))
                    .exp()
                    .sum()
                )
            )
            tag = ("terminal" if end else "productive") + (
                "-initial" if run == 1 else "-later"
            )
            groups[tag].append((pe, mass))
        report[directory.name] = {
            k: {
                "n": len(v),
                "mean_p_end": sum(i for i, _ in v) / len(v),
                "mean_p_verified": sum(m for _, m in v) / len(v),
            }
            for k, v in groups.items()
        }
    (root / "teacher-probe.json").write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    probe(p.parse_args().root)
