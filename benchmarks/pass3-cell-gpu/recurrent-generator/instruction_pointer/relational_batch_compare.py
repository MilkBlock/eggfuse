"""Pair native trials across batch sizes or full-model widths at equal exposure."""

import csv
import json
import os

from partner_index_worlds import args
from relational_corpus import directory


def read(path):
    return json.loads(path.read_text())


def summarize(a):
    home = a.out / "continuation-exposure"
    models, trials, checks = {}, {}, {}
    axis = os.getenv("RC_COMPARE", "batch")
    if axis not in ("batch", "width"):
        raise ValueError("RC_COMPARE must be batch or width")
    left, right = (16, 256) if axis == "batch" else (64, 216)
    for arm in (left, right):
        width, batch = (64, arm) if axis == "batch" else (arm, 256)
        run = home / f"relcell-d{width}-l2-ce-b{batch}-s71-nall-t500000"
        models[arm] = dict(
            summary=read(run / "summary.json"),
            config=read(run / "config.json"),
            binding=read(run / "binding-test.json")["all"],
        )
        trials[arm] = {
            (r["case"], r["seed"], r["cap"]): r for r in read(run / "native-final.json")
        }
        checks[arm] = sorted(
            (int(p.stem.split("-")[-1]), read(p)["all"])
            for p in run.glob("validation-*.json")
        )
    config = models[left]["config"]
    for field in (
        "width" if axis == "batch" else "batch_states",
        "depth",
        "seed",
        "lr",
        "clip",
        "optimizer",
        "weight_decay",
        "objective",
        "budget",
        "data",
        "population",
    ):
        if config[field] != models[right]["config"][field]:
            raise ValueError(f"unmatched {field}")
    if trials[left].keys() != trials[right].keys() or len(trials[left]) != 60:
        raise ValueError("unmatched native schedule")
    rows = []
    for (case, seed, cap), small in trials[left].items():
        big = trials[right][case, seed, cap]
        row = dict(case=case, seed=seed, cap=cap if cap is not None else "full")
        if any("native_failure" in r for r in (small, big)):
            row.update(
                failure_small=small.get("native_failure"),
                failure_large=big.get("native_failure"),
            )
        else:
            first, second = set(small["facts"]), set(big["facts"])
            row.update(
                same_graph=small["graph"] == big["graph"],
                same_facts=first == second,
                only_small=len(first - second),
                only_large=len(second - first),
            )
            for k in (
                "paid",
                "covered",
                "reference",
                "coverage",
                "ops",
                "ept",
                "eps",
                "continuation_ept",
                "wall",
                "higher_selected",
                "higher_completed",
            ):
                row[k + "_small"] = small[k]
                row[k + "_large"] = big[k]
        rows.append(row)
    out = directory(a)
    with (out / f"{axis}-{left}-{right}-native.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, list(dict.fromkeys(k for row in rows for k in row)))
        w.writeheader()
        w.writerows(rows)
    (out / f"{axis}-{left}-{right}-summary.json").write_text(
        json.dumps(dict(models=models, checkpoints=checks), indent=2)
    )


if __name__ == "__main__":
    summarize(args())
