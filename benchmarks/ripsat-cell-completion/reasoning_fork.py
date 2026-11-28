"""Only offline: add further neural proposals *before* the original failing publication."""

import argparse
import gzip
import json
from collections import Counter
from pathlib import Path

import torch

from calculus_model import CalculusPointer
from calculus_public import public_frames
from native_receiver import receiver
from subset_eval import draw
from train_one_round import encode, tensor_rows


@torch.inference_mode()
def audit(old, root, worker):
    torch.set_num_threads(1)
    keys = {
        (r["uid"], r["model"], r["seed"])
        for r in json.loads((root / "close-audit.json").read_text())["records"]
    }
    with gzip.open(old / "test.jsonl.gz", "rt") as src:
        init = {w["uid"]: w["initial"] for line in src for w in [json.loads(line)]}
    models = {}
    nt = len(json.loads((old / "program.json").read_text())["source_core"]["tables"])
    for seed in (71, 113):
        m = CalculusPointer(nt, 8, True).eval()
        tag = f"subset-end-{seed}"
        m.load_state_dict(torch.load(old / tag / "weights.pt", weights_only=True))
        models[tag] = m
    stats = Counter()
    records = []
    with (
        receiver(worker, old / "program.json") as (run, frames),
        gzip.open(next(old.glob("rollout-*.jsonl.gz")), "rt") as src,
    ):
        for line in src:
            r = json.loads(line)
            key = r["uid"], r["model"], r["seed"]
            if key not in keys or (r["trial"], r["budget"], r["policy"]) != (
                0,
                64,
                "autonomous",
            ):
                continue
            model = models[r["model"]]
            w = r["windows"][-1]
            n = w["run"]
            ir = init[r["uid"]]
            tape = r["tape"]
            run(ir, [t for t in tape if t["run"] < n], through=n - 1)
            frame = list(
                public_frames(map(json.loads, frames.read_text().splitlines()))
            )[-1]
            x, refs = encode(frame)
            base = model.memory(tensor_rows([x]))

            def names(t, refs=refs):
                return (
                    t["rule"],
                    *[
                        refs.index(
                            (p["address"]["token"], p["address"]["op"], p["version"])
                        )
                        for p in t["parents"]
                    ],
                )

            initial = dict.fromkeys(map(tuple, w["raw"]))
            if list(initial) != [names(t) for t in tape if t["run"] == n]:
                raise ValueError("different public bindings")
            for seed in (419, 563):
                rng = torch.Generator().manual_seed(
                    seed + r["seed"] + int(r["uid"][:8], 16)
                )
                hist = dict(initial)
                draft = tape.copy()
                for extra in range(4, 25, 4):
                    mem = model.read_draft(base, [list(hist)])
                    mem = (*mem[:-1], mem[-1][:, :8])
                    for d in draw(model, mem, torch.tensor([2] * 8), 4, rng):
                        if d in hist or len(draft) >= 64:
                            continue
                        hist[d] = None
                        parents = [
                            {"address": {"token": o, "op": p}, "version": v}
                            for o, p, v in (refs[d[1]], refs[d[2]])
                        ]
                        draft.append(
                            {
                                "token": len(draft) + 1,
                                "run": n,
                                "rule": d[0],
                                "parents": parents,
                            }
                        )
                    if extra in (8, 24):
                        q = run(ir, draft, through=n)
                        g = sum(v for i, v in q["credit"]["origins"] if i > len(tape))
                        records.append(
                            {
                                "uid": key[0],
                                "model": key[1],
                                "generation_seed": key[2],
                                "fork_seed": seed,
                                "extra": extra,
                                "additional_paid": len(draft) - len(tape),
                                "gain": g,
                                "changed": q["last_run_changed"],
                            }
                        )
                        stats[f"regained_{extra}"] += g > 0
    if len(records) != 4 * len(keys):
        raise ValueError("incomplete forks")
    (root / "neural-forks.json").write_text(
        json.dumps({"counts": stats, "records": records}, indent=2)
    )
    print(stats)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for k in ("old", "root", "worker"):
        p.add_argument(k, type=Path)
    a = p.parse_args()
    audit(a.old, a.root, a.worker)
