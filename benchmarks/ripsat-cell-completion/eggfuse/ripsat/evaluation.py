"""Native neural execution and separate offline reference scoring."""

import gzip
import json
from collections import Counter, defaultdict
from itertools import islice
from pathlib import Path

import torch

from .data import check_program, worlds
from .graphs import canonical, matched_rows, runtime_rows, stats, trajectory_counts
from .model import CalculusPointer
from .native import receiver, resolve_worker
from .rollout import rollout


def load_model(checkpoint, program):
    checkpoint = Path(checkpoint)
    conf = json.loads((checkpoint / "config.json").read_bytes())
    core = json.loads(Path(program).read_bytes())["source_core"]
    tables = len(core["tables"])
    rules = len(core["rulesets"][0]["rules"])
    dims = {k: conf[k] for k in ("width", "layers", "heads")}
    model = CalculusPointer(tables, rules, conf.get("use_end", True), **dims)
    model.load_state_dict(
        torch.load(checkpoint / "weights.pt", map_location="cpu", weights_only=True)
    )
    return model.eval()


def _execute(model, initial, run, frames, budget, seed, policy, capacity):
    if budget < 1 or capacity < 1:
        raise ValueError("Budget and window capacity must be positive")
    if not callable(policy):
        supported = {"fixed", "factorized-random"}
        supported.update(
            {"autonomous"} if model.use_end else {"historical-first", "historical-wor"}
        )
        if policy not in supported:
            raise ValueError(f"Unsupported policy for this checkpoint: {policy}")
    with torch.inference_mode():
        result = rollout(model, initial, run, frames, policy, budget, seed, capacity)
    result.update(
        budget=budget,
        policy=getattr(policy, "__name__", type(policy).__name__)
        if callable(policy)
        else policy,
        generation_seed=seed,
    )
    return result


def complete(
    model,
    initial,
    *,
    worker=None,
    program=None,
    budget=64,
    seed=193,
    policy="autonomous",
    capacity=8,
):
    """Run one graph. Pass only the initial rows, never the reference closure."""
    from .data import ASSETS

    with receiver(resolve_worker(worker), program or ASSETS / "calculus.json") as (
        run,
        frames,
    ):
        return _execute(model, initial, run, frames, budget, seed, policy, capacity)


def _counts(world, result):
    reference = runtime_rows(world["final"])
    base = matched_rows(runtime_rows(world["initial"]), reference)
    actual = runtime_rows(result["final"])
    key = canonical(reference, pin_boundaries=True)
    return trajectory_counts(
        result,
        canonical(actual, pin_boundaries=True) == key,
        len(matched_rows(actual, reference) - base),
        len(reference) - len(base),
        lambda snapshot: canonical(runtime_rows(snapshot), pin_boundaries=True) == key,
    )


def evaluate(
    root,
    checkpoint,
    output,
    *,
    worker=None,
    split="test",
    limit=None,
    budget=64,
    seed=193,
    policy="autonomous",
    capacity=8,
):
    """Evaluate the split and save raw trajectories usable by the offline visualizer."""
    if limit is not None and limit < 1:
        raise ValueError("limit must be positive")
    program = check_program(root)
    model = (
        checkpoint
        if isinstance(checkpoint, torch.nn.Module)
        else load_model(checkpoint, program)
    )
    worker = resolve_worker(worker)
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    totals = Counter()
    levels = defaultdict(Counter)
    with (
        receiver(worker, program) as (run, frames),
        gzip.open(output / "comparisons.jsonl.gz", "wt") as dest,
    ):
        for world in islice(worlds(root, split), limit):
            if "initial" not in world or "final" not in world:
                raise ValueError(
                    "This historical split contains training tensors only. Use a held-out split with native snapshots."
                )
            result = _execute(
                model,
                world["initial"],
                run,
                frames,
                budget,
                seed + int(world["uid"][:8], 16),
                policy,
                capacity,
            )
            c = _counts(world, result)
            totals.update(c)
            levels[
                str(world["depth"]) if world["depth"] is not None else "Unknown"
            ].update(c)
            original = {
                k: world[k]
                for k in (
                    "uid",
                    "depth",
                    "entry",
                    "initial",
                    "final",
                    "teacher_requests",
                )
                if k in world
            }
            print(
                json.dumps(
                    {"world": original, "completion": result, "metrics": stats(c)},
                    separators=(",", ":"),
                ),
                file=dest,
            )
    if not totals["worlds"]:
        raise ValueError("No evaluation worlds found")
    summary = {
        "checkpoint": None
        if isinstance(checkpoint, torch.nn.Module)
        else str(checkpoint),
        "model": type(model).__name__,
        "seed": seed,
        "budget": budget,
        "policy": result["policy"],
        "parameters": sum(p.numel() for p in model.parameters()),
        "metrics": stats(totals),
        "by_depth": {k: stats(c) for k, c in levels.items()},
    }
    (output / "metrics.json").write_text(json.dumps(summary, indent=2))
    return summary
