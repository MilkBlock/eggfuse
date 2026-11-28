"""Replay both baselines through the same CCP schedule and retain native failure evidence."""

import json

import torch

from exposure_eval import Database, SourcePanic, Trials
from exposure_worlds import HELD
from partner_index_worlds import args
from relational_corpus import directory
from scaling_archive import directory as native_scratch


def controls(a):
    torch.set_num_threads(1)
    native_scratch(a)
    db = Database(directory(a) / "baseline-native.sqlite")
    for name in ("random", "history"):
        rows = []
        path = directory(a) / (name + "-native.json")
        for case in ("loopfact", "fact", "sum-divisors", *HELD):
            for seed in (193, 307):
                run = Trials(a, db, case, name, seed, unique=False)
                for cap in (16, 32, 64, 128, 256, None):
                    row = dict(case=case, model=name, cap=cap, seed=seed)
                    try:
                        outcome = run.trial(cap)
                    except SourcePanic as exc:
                        row["native_failure"] = exc.evidence["stderr"]
                        row["observed_replies"] = len(exc.evidence["observed_replies"])
                    else:
                        r = outcome["r"]
                        requests = outcome["requests"]
                        first = next(
                            (j for j, x in enumerate(requests, 1) if x["ops"]),
                            len(requests),
                        )
                        rest = requests[first:]
                        row.update(
                            {
                                k: r[k]
                                for k in (
                                    "covered",
                                    "reference",
                                    "coverage",
                                    "ept",
                                    "eps",
                                    "ops",
                                    "graph",
                                    "facts",
                                    "receipts",
                                    "wall",
                                    "stats",
                                )
                            }
                        )
                        row.update(
                            paid=len(requests),
                            continuation_ept=sum(x["ops"] for x in rest) / len(rest)
                            if rest
                            else None,
                        )
                    rows.append(row)
                    tmp = path.with_suffix(".tmp")
                    tmp.write_text(json.dumps(rows))
                    tmp.replace(path)
    db.db.close()


if __name__ == "__main__":
    controls(args())
