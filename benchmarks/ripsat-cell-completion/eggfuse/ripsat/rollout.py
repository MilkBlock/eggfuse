"""Neural proposal from public state and its own draft history."""

import json
import operator
import time

import numpy as np
import torch

from .encoding import encode, public_frames
from .model import tensor_rows
from .sampling import draw, finish_without_replacement


def page(model, frame, policy, capacity, generator, stop_rng, rng, offset):
    if policy == "factorized-random":
        refs = [(a["token"], a["op"], v["version"]) for a, v in frame["updates"]]
        rules = torch.randint(
            model.role.num_embeddings, (capacity,), generator=generator
        )
        parents = torch.randint(len(refs), (capacity, 2), generator=generator)
        proposals = [tuple(t) for t in torch.cat((rules[:, None], parents), 1).tolist()]
        history = dict.fromkeys(proposals)
        end_p = None
    else:
        rows, refs = encode(frame)
        base = model.memory(tensor_rows([rows]))
        end_p = base[-1][0].softmax(0)[-1].item() if model.use_end else None
        # At a fresh publication: one categorical END/continue decision.
        # Conditional on continue, sample from the exact remaining Rule marginal.
        if policy == "autonomous" and torch.rand((), generator=stop_rng).item() < end_p:
            return [], [], True, end_p
        history = {}
        proposals = []
        sizes = [2] * model.role.num_embeddings
        chunk = 4 if model.use_end else capacity
        for start in range(0, capacity, chunk):
            mem = model.read_draft(base, [list(history)]) if model.use_end else base
            mem = (*mem[:-1], mem[-1][:, : len(sizes)])
            raw = draw(
                model, mem, torch.tensor(sizes), min(chunk, capacity - start), generator
            )
            proposals.extend(raw)
            history.update(dict.fromkeys(raw))
        if policy == "historical-wor":
            extra, _ = finish_without_replacement(
                model, mem, sizes, list(history), capacity, rng
            )
            history.update(dict.fromkeys(extra))
    return sign_requests(history, refs, frame["run"], offset), proposals, False, end_p


def sign_requests(history, refs, run, offset):
    """Resolve public port indices into named addresses; preserve variable parent arity."""
    signed = []
    for i, (rule, *parents) in enumerate(history, 1):
        if any(p < 0 or p >= len(refs) for p in parents):
            raise ValueError("Parent index outside the supplied public view")
        named = []
        for parent in parents:
            owner, op, version = refs[parent]
            named.append({"address": {"token": owner, "op": op}, "version": version})
        signed.append({"token": offset + i, "rule": rule, "parents": named, "run": run})
    return signed


def rollout(model, init, run, frames, policy, budget, seed, window_capacity=8):
    generator = torch.Generator().manual_seed(seed)
    stop_rng = torch.Generator().manual_seed(seed + 1000003)
    rng = np.random.default_rng(seed)
    tape = []
    record = []
    start = time.perf_counter()
    state = run(init, [], through=0)
    deltas = [json.loads(l) for l in frames.read_text().splitlines()]
    run_id = 1
    while len(tape) < budget:
        if not deltas or deltas[-1]["run"] < run_id:
            reason = "source_schedule"
            break
        current = list(public_frames(deltas[:run_id]))[-1]
        if current["run"] != run_id:
            raise ValueError("noncontiguous publication")
        capacity = min(window_capacity, budget - len(tape))
        if callable(policy):
            # The custom decoder sees only published observations and its own RNG.
            proposals = policy(model, current, capacity, generator)
            end = proposals is None
            prob = None
            if isinstance(proposals, torch.Tensor):
                proposals = proposals.tolist()
            raw = [] if end else [tuple(map(operator.index, t)) for t in proposals]
            if len(raw) > capacity:
                raise ValueError("Policy exceeded its proposal budget")
            refs = [(a["token"], a["op"], v["version"]) for a, v in current["updates"]]
            req = sign_requests(dict.fromkeys(raw), refs, run_id, len(tape))
        else:
            req, raw, end, prob = page(
                model, current, policy, capacity, generator, stop_rng, rng, len(tape)
            )
        record.append(
            {
                "run": run_id,
                "raw": raw,
                "paid": len(req),
                "end": end,
                "end_probability": prob,
                "before": state["final"],
            }
        )
        if end:
            reason = "model_end"
            break
        if not req:
            raise ValueError("unexpected empty batch")
        tape.extend(req)
        state = run(init, tape, through=run_id)
        if state["unused"]:
            raise ValueError("source window closed before issue")
        deltas = [json.loads(l) for l in frames.read_text().splitlines()]
        run_id += 1
    else:
        reason = "paid_cap"
    elapsed = time.perf_counter() - start
    return {
        "reason": reason,
        "windows": record,
        "tape": tape,
        "counts": state["counts"],
        "credit": state["credit"],
        "final": state["final"],
        "seconds": elapsed,
    }
