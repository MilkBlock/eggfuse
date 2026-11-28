"""Publish native budget curves from the saved ledgers to the local training dashboard."""

import argparse
import csv
import hashlib
import importlib.util
from collections import defaultdict
from pathlib import Path


def publish(root, dashboard, logdir):
    spec = importlib.util.spec_from_file_location("cell_dashboard", dashboard)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    def read(path):
        with path.open() as f:
            return list(csv.DictReader(f))

    with module.projection_lock(logdir):
        sink = module.Sink(logdir)
        for run_dir in (
            "old-window",
            "native",
            "paired-time",
            "deep-native",
            "composition-native",
        ):
            path = root / run_dir / "results.csv"
            if not path.is_file():
                continue
            rows = read(path)
            groups = defaultdict(dict)
            for row in rows:
                key = row["model"]
                step = int(row["budget"])
                prefix = row["policy"]
                bucket = groups[key].setdefault(step, {})
                for metric in (
                    "saturation",
                    "coverage",
                    "early_stop",
                    "EPT",
                    "EPS",
                    "avg_paid",
                    "post_sat_per_world",
                    "repeat_rate",
                    "met_budget",
                    "explicit_true_end",
                ):
                    if row[metric]:
                        bucket[f"{prefix}/{metric}"] = float(row[metric])
                bucket[f"{prefix}/unsaturated_close"] = int(
                    row["source_incomplete"]
                ) / int(row["worlds"])
            for model, points in groups.items():
                sig = hashlib.sha256(repr(sorted(points.items())).encode()).hexdigest()
                sink.publish(
                    f"RipSat scaling {run_dir} {model}",
                    sig,
                    {
                        "source": str(path),
                        "model": model,
                        "x": "paid request limit",
                        "split": run_dir,
                    },
                    sorted(points.items()),
                )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for arg in ("root", "dashboard", "logdir"):
        p.add_argument(arg, type=Path)
    a = p.parse_args()
    publish(a.root, a.dashboard, a.logdir)
