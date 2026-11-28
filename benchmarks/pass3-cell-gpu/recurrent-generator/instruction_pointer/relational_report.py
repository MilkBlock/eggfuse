"""Build a reviewable snapshot from original live journals, locked splits and native ledgers."""

import csv
import json

from partner_index_worlds import args
from relational_corpus import directory


def write_csv(path, rows):
    if not rows:
        return
    columns = list(dict.fromkeys(k for row in rows for k in row))
    temp = path.with_suffix(".tmp")
    with temp.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)
    temp.replace(path)


def report(a):
    root = directory(a)
    models, checkpoints, native = [], [], []

    def add(name, rows):
        for row in rows:
            native.append(
                dict(
                    model=name,
                    **{
                        k: row[k]
                        for k in (
                            "case",
                            "seed",
                            "cap",
                            "paid",
                            "ops",
                            "covered",
                            "reference",
                            "coverage",
                            "ept",
                            "eps",
                            "wall",
                            "continuation_ept",
                            "graph",
                            "native_failure",
                            "higher_selected",
                            "higher_completed",
                        )
                        if k in row
                    },
                )
            )

    for d in sorted((a.out / "continuation-exposure").glob("relcell-*/")):
        source = next(d.glob("*-live.jsonl"), None)
        if not source:
            continue
        with source.open() as f:
            rows = [
                json.loads(line)["metrics"]
                for line in f
                if line.endswith("\n") and '"train/steps"' in line
            ]
        if not rows:
            continue
        x = rows[-1]
        summary = d / "summary.json"
        models.append(
            dict(
                model=d.name,
                complete=summary.exists(),
                stopped_by_user=(d / "stopped.json").is_file(),
                **{
                    k: x[k]
                    for k in (
                        "parameters/total",
                        "parameters/backward",
                        "train/states",
                        "train/targets",
                        "train/tokens",
                        "train/steps",
                        "train/seconds",
                        "train/tokens_per_s",
                        "train/clipped_fraction",
                        "train/ce",
                    )
                },
            )
        )
        for file in sorted(d.glob("validation-*.json")):
            data = json.loads(file.read_text())
            for key, c in data.items():
                checkpoints.append(
                    dict(
                        model=d.name,
                        exposure=int(file.stem.split("-")[-1]),
                        group=key,
                        **c,
                    )
                )
        if (d / "native-final.json").is_file():
            add(d.name, json.loads((d / "native-final.json").read_text()))
    for name in ("random", "history"):
        f = root / (name + "-native.json")
        if f.exists():
            add(name, json.loads(f.read_text()))
    write_csv(root / "models.csv", models)
    write_csv(root / "validation.csv", checkpoints)
    write_csv(root / "native.csv", native)


if __name__ == "__main__":
    report(args())
