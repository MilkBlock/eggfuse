"""Fixed-policy CCP v0.1 execution of a saved relational checkpoint."""

from collections import Counter, defaultdict
from functools import lru_cache
from tempfile import TemporaryFile
from types import SimpleNamespace

import torch

from exposure_data import observed
from exposure_eval import is_source_panic
from exposure_policy import policy
from relational_cell import RelationalCell
from scaling_archive import directory
from scaling_eval import HeldoutLedger


def generated_units(trace):
    """A generated root is one token even when its suffix uses additional paid requests."""
    groups = defaultdict(Counter)
    for uid, entry in trace.entries.items():
        higher = trace.higher.get(uid)
        credit = (higher or entry)["effective_ops"]
        for name in (
            "all",
            "higher" if higher else "primitive",
            f"arity_{len(entry['refs'])}",
        ):
            counts = groups[name]
            counts["issued"] += 1
            counts["admitted"] += entry["status"] == "accepted"
            counts["with_new_ops"] += credit > 0
            counts["ops"] += credit
            counts["fully_executed_higher"] += int(bool(higher and higher["completed"]))
            counts["internal_requests"] += len(higher["steps"]) if higher else 0
            counts["reply_" + entry["status"]] += 1
    return groups


@lru_cache(8)
def environment(options, case):
    a = SimpleNamespace(**dict(options))
    a._native_scratch = None
    directory(a)
    _, world, align = policy(a, case, "random", False)
    return a, world, align


@torch.no_grad()
def measure(options, checkpoint, cases=("loopfact",), caps=(256,)):
    torch.set_num_threads(1)
    snap = torch.load(checkpoint, map_location="cpu", weights_only=True)
    net = RelationalCell(snap["width"], snap["depth"])
    net.load_state_dict(snap["model"])
    net.eval()
    results = []
    for case in cases:
        a, w, align = environment(options, case)
        for seed in (193, 307):
            for cap in caps:
                trace = HeldoutLedger()
                with TemporaryFile() as err:
                    try:
                        r, trace = observed(
                            w, align, a, net, seed, cap, trace=trace, native_stderr=err
                        )
                    except (RuntimeError, OSError, EOFError, ValueError):
                        err.seek(0)
                        details = err.read().decode(errors="replace")
                        if not is_source_panic(details):
                            raise
                        results.append(
                            dict(
                                case=case,
                                seed=seed,
                                cap=cap,
                                native_failure=details,
                                observed_replies=getattr(trace, "responses", ()),
                            )
                        )
                        continue
                ops = {e["uid"]: e["effective_ops"] for e in trace.entries.values()}
                for h in trace.higher.values():
                    ops.update(
                        (step["uid"], step["effective_ops"]) for step in h["steps"]
                    )
                ordered = [ops[rep[0]] for *_, rep in trace.responses]
                assert len(ordered) == r["stats"]["paid"] and sum(ordered) == r["ops"]
                first = next((j for j, v in enumerate(ordered, 1) if v), len(ordered))
                results.append(
                    dict(
                        case=case,
                        seed=seed,
                        cap=cap,
                        paid=len(ordered),
                        continuation_ept=sum(ordered[first:]) / (len(ordered) - first)
                        if first < len(ordered)
                        else None,
                        generated=generated_units(trace),
                        higher_selected=r["stats"].get("higher_selected", 0),
                        higher_completed=r["stats"].get("higher_completed", 0),
                        **{
                            k: r[k]
                            for k in (
                                "ops",
                                "covered",
                                "reference",
                                "coverage",
                                "ept",
                                "eps",
                                "graph",
                                "facts",
                                "receipts",
                                "wall",
                            )
                        },
                    )
                )
    return results


if __name__ == "__main__":
    import json
    import os
    from pathlib import Path

    from partner_index_worlds import args

    a = args()
    weight = Path(os.environ["RC_PROBE_CHECKPOINT"])
    opts = tuple(
        sorted((k, tuple(v) if isinstance(v, list) else v) for k, v in vars(a).items())
    )
    runs = measure(opts, weight)
    exposure = int(weight.stem.removeprefix("weights-"))
    reference = json.loads((weight.parent / f"native-{exposure}.json").read_text())
    for old, run in zip(reference, runs, strict=True):
        for k in ("case", "seed", "paid", "graph", "facts", "receipts", "ops"):
            if run[k] != old[k]:
                raise ValueError(f"native replay differs at {k}")
        totals = run["generated"]["all"]
        if (
            totals["issued"] + totals["internal_requests"] != run["paid"]
            or totals["ops"] != run["ops"]
        ):
            raise ValueError("generated Token and paid request ledger mismatch")
    (weight.parent / f"generated-units-{exposure}.json").write_text(json.dumps(runs))
