"""Matched full-Cell training, with random draft subsets and optional joint unlikelihood."""

import argparse
import hashlib
import json
import os
import random
import subprocess
import time
from pathlib import Path

import torch

from subset_model import SubsetPointer, load_examples


def subset(data, rng, mode):
    rows, histories, remaining = [], [], []
    for _, x, full in data:
        y = full.copy()
        rng.shuffle(y)
        length = rng.randrange(len(y)) if mode != "plain" else 0
        rows.append(x)
        histories.append(y[:length])
        remaining.append(y[length:])
    return rows, histories, remaining


def train(corpus, root, mode, seed, script, exposure):
    out = root / f"{mode}-{seed}"
    out.mkdir(exist_ok=False)
    torch.set_num_threads(2)
    torch.manual_seed(seed)
    rng = random.Random(seed)
    data = [x for x in load_examples(root / "train.jsonl.gz") if x[2]]
    val = [x for x in load_examples(root / "validation.jsonl.gz") if x[2]]
    program = json.loads((corpus / "recipe/program.json").read_bytes())["source_core"]
    model = SubsetPointer(len(program["tables"]), len(program["rulesets"][0]["rules"]))
    params = sum(p.numel() for p in model.parameters())
    opt = torch.optim.AdamW(model.parameters(), lr=0.001)
    strength = float(mode == "ul")
    with (out / "live.jsonl").open("w", buffering=1) as f:

        def log(kind, **kwargs):
            print(json.dumps(dict(kind=kind, **kwargs)), file=f, flush=True)

        log(
            "config",
            model=f"ripsat-subset-{mode}-s{seed}",
            registered=params,
            pid=os.getpid(),
            training_seed=seed,
            git=subprocess.check_output(
                ["git", "rev-parse", "HEAD"], text=True
            ).strip(),
            data_version=root.name,
            source_sha256=hashlib.sha256(
                Path(__file__).with_name("subset_model.py").read_bytes()
            ).hexdigest(),
            width=32,
            batch_states=64,
            optimizer="AdamW",
            lr=0.001,
            gradient_clip=1.0,
            lambda_ul=strength,
            checkpoint=str(out / "weights.pt"),
            objective=mode,
            exposure_goal=exposure,
        )
        dashboard = subprocess.Popen(
            [
                Path.home() / ".local/share/cell-tracking/venv/bin/python",
                script,
                "journal",
                "--path",
                out / "live.jsonl",
                "--logdir",
                os.environ["CELL_SWANLOG"],
            ]
        )
        v_rng = random.Random(399)
        vb = [subset(val[i : i + 64], v_rng, mode) for i in range(0, len(val), 64)]
        seen, targets = set(), set()
        steps = n = nc = 0
        fwd = backward = optim = total_ce = total_obj = 0.0
        start = time.perf_counter()
        while n < exposure:
            rng.shuffle(data)
            for i in range(0, len(data), 64):
                batch = data[i : i + 64]
                x, hist, y = subset(batch, rng, mode)
                seen.update(row[0] for row in batch)
                targets.update((row[0], t) for row, g in zip(batch, y) for t in g)
                count = sum(map(len, y))
                t = time.perf_counter()
                opt.zero_grad(set_to_none=True)
                obj, ce = model.objective(x, hist, y, strength)
                fwd += time.perf_counter() - t
                t = time.perf_counter()
                obj.backward()
                norm = torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
                backward += time.perf_counter() - t
                t = time.perf_counter()
                opt.step()
                optim += time.perf_counter() - t
                prev = n
                n += count
                steps += 1
                total_ce += float(ce.detach()) * len(x)
                total_obj += float(obj.detach()) * len(x)
                nc += len(x)
                if prev // 10000 != n // 10000 or n >= exposure or steps == 1:
                    with torch.no_grad():
                        vce = sum(
                            float(model.objective(*b)[1]) * len(b[0]) for b in vb
                        ) / len(val)
                    elapsed = time.perf_counter() - start
                    connected = sum(
                        p.numel() for p in model.parameters() if p.grad is not None
                    )
                    metrics = {
                        "train_ce": total_ce / nc,
                        "objective": total_obj / nc,
                        "validation_ce": vce,
                        "lr": 0.001,
                        "gradient_norm": float(norm),
                        "parameters_forward": connected,
                        "parameters_connected": connected,
                        "training_states": len(seen),
                        "unique_full_targets": len(targets),
                        "optimizer_steps": steps,
                        "exposures": n,
                        "training_seconds": elapsed,
                        "tokens_per_second": n / elapsed,
                        "forward_seconds": fwd,
                        "backward_seconds": backward,
                        "optimizer_seconds": optim,
                    }
                    log("metrics", step=n, metrics=metrics)
                    total_ce = total_obj = 0.0
                    nc = 0
                if n >= exposure:
                    break
        torch.save(model.state_dict(), out / "weights.pt")
        (out / "training.json").write_text(
            json.dumps(
                dict(parameters=params, seed=seed, mode=mode, **metrics), indent=2
            )
        )
        log("finish")
        if dashboard.wait(timeout=120):
            raise RuntimeError("dashboard export failed")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for name in ("corpus", "root", "swan_script"):
        p.add_argument(name, type=Path)
    p.add_argument("mode", choices=("plain", "subset", "ul"))
    p.add_argument("seed", type=int)
    p.add_argument("--exposure", type=int, default=500000)
    a = p.parse_args()
    train(a.corpus, a.root, a.mode, a.seed, a.swan_script, a.exposure)
