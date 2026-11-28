"""Train a calculus vocabulary historical pointer or subset completion with END."""

import argparse
import json
import os
import random
import subprocess
import time
from pathlib import Path

import torch

from calculus_model import CalculusPointer, batch, samples


def fit(root, script, history, seed, goal):
    mode = "subset-end" if history else "historical"
    out = root / f"{mode}-{seed}"
    out.mkdir(exist_ok=False)
    torch.manual_seed(seed)
    torch.set_num_threads(2)
    rng = random.Random(seed)
    c = json.loads((root / "program.json").read_bytes())["source_core"]
    model = CalculusPointer(len(c["tables"]), len(c["rulesets"][0]["rules"]), history)
    total = sum(p.numel() for p in model.parameters())
    opt = torch.optim.AdamW(model.parameters(), lr=0.001)
    data = samples(root, "train", history)
    val = samples(root, "validation", history)
    vr = random.Random(17)
    vb = [batch(val[i : i + 128], vr, history) for i in range(0, len(val), 128)]
    with (out / "live.jsonl").open("w", buffering=1) as stream:

        def log(x):
            print(json.dumps(x), file=stream, flush=True)

        log(
            {
                "kind": "config",
                "model": mode,
                "registered": total,
                "pid": os.getpid(),
                "training_seed": seed,
                "git": subprocess.check_output(
                    ["git", "rev-parse", "HEAD"], text=True
                ).strip(),
                "data_version": root.name,
                "checkpoint": str(out / "weights.pt"),
                "objective": "complete Cell CE",
                "batch_states": 128,
                "optimizer": "AdamW",
                "lr": 0.001,
                "gradient_clip": 1.0,
                "exposure_goal": goal,
                "width": 32,
            }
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
        n = steps = ends = 0
        seen = set()
        targets = set()
        ce_sum = nstate = fw = bw = op = 0
        start = time.perf_counter()
        while n < goal:
            rng.shuffle(data)
            for i in range(0, len(data), 128):
                part = data[i : i + 128]
                args = batch(part, rng, history)
                seen.update(row[0] for row in part)
                targets.update(
                    (row[0], t) for row, ls in zip(part, args[2]) for t in ls
                )
                t = time.perf_counter()
                opt.zero_grad(set_to_none=True)
                loss = model.completion_loss(*args)
                fw += time.perf_counter() - t
                t = time.perf_counter()
                loss.backward()
                norm = torch.nn.utils.clip_grad_norm_(model.parameters(), 1)
                bw += time.perf_counter() - t
                t = time.perf_counter()
                opt.step()
                op += time.perf_counter() - t
                prev = n
                n += sum(map(len, args[2]))
                ends += sum(args[3])
                steps += 1
                ce_sum += float(loss.detach()) * len(part)
                nstate += len(part)
                if steps == 1 or prev // 10000 != n // 10000 or n >= goal:
                    with torch.no_grad():
                        v = sum(
                            float(model.completion_loss(*b)) * len(b[0]) for b in vb
                        ) / len(val)
                    sec = time.perf_counter() - start
                    con = sum(
                        p.numel() for p in model.parameters() if p.grad is not None
                    )
                    metrics = {
                        "train_ce": ce_sum / nstate,
                        "validation_ce": v,
                        "exposures": n,
                        "end_exposures": ends,
                        "optimizer_steps": steps,
                        "training_states": len(seen),
                        "unique_full_targets": len(targets),
                        "training_seconds": sec,
                        "tokens_per_second": n / sec,
                        "lr": 0.001,
                        "gradient_norm": float(norm),
                        "parameters_forward": con,
                        "parameters_connected": con,
                        "forward_seconds": fw,
                        "backward_seconds": bw,
                        "optimizer_seconds": op,
                    }
                    log({"kind": "metrics", "step": n, "metrics": metrics})
                    ce_sum = nstate = 0
                    if prev // 100000 != n // 100000:
                        torch.save(model.state_dict(), out / f"weights-{n}.pt")
                if n >= goal:
                    break
        torch.save(model.state_dict(), out / "weights.pt")
        (out / "training.json").write_text(
            json.dumps(dict(parameters=total, seed=seed, **metrics), indent=2)
        )
        log({"kind": "finish"})
        if dashboard.wait(timeout=120):
            raise RuntimeError("SwanLab failure")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    p.add_argument("script", type=Path)
    p.add_argument("mode", choices=["historical", "subset-end"])
    p.add_argument("seed", type=int)
    p.add_argument("--goal", type=int, default=500000)
    a = p.parse_args()
    fit(a.root, a.script, a.mode == "subset-end", a.seed, a.goal)
