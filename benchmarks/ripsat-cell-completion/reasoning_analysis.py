"""Render scaling curves from native outcome ledgers, clustering repeated draws by initial graph."""

import argparse
import csv
import gzip
import json
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import itertools

import matplotlib.pyplot as plt
import numpy as np

SIZES = ("20k", "100k", "1m", "10m")
DATA = (1000, 10000, 100000)


def records(path):
    with gzip.open(path, "rt") as f:
        return [json.loads(line) for line in f]


def average(rows, num, denom="worlds"):
    return sum(r[num] for r in rows) / sum(r[denom] for r in rows)


def summarize(root):
    stats = {}
    for f in sorted(root.glob("*/training.json")):
        cfg = json.loads((f.parent / "config.json").read_text())
        stats[f.parent.name] = {**cfg, **json.loads(f.read_text())}
    raw = records(root / "native/trajectories.jsonl.gz")
    timer = records(root / "paired-time/trajectories.jsonl.gz")
    all_windows = records(root / "old-window/trajectories.jsonl.gz")
    time_lookup = {
        (r["uid"], r["model"], r["policy"], r["seed"], r["budget"]): r for r in raw
    }
    for r in timer:
        v = time_lookup[r["uid"], r["model"], r["policy"], r["seed"], r["budget"]]
        if any(
            r[k] != v[k]
            for k in (
                "new_rows",
                "exact",
                "paid",
                "ops",
                "reason",
                "productive_new_ref",
            )
        ):
            raise ValueError("isolated and primary native outcomes differ")

    def select(tag, rows=raw, p="autonomous"):
        return [
            r
            for r in rows
            if r["model"] == tag + "-w8" and r["budget"] == 64 and r["policy"] == p
        ]

    cases = defaultdict(list)

    def compare(x, y):
        a = defaultdict(list)
        b = defaultdict(list)
        for r in x:
            a[r["uid"]].append(r["exact"])
        for r in y:
            b[r["uid"]].append(r["exact"])
        if a.keys() != b.keys() or not a:
            raise ValueError("unpaired structures")
        d = np.asarray([np.mean(b[k]) - np.mean(a[k]) for k in sorted(a)])
        boot = np.random.default_rng(73).choice(d, size=(10000, len(d))).mean(1)
        return {
            "change": float(np.mean(d)),
            "worlds": len(d),
            "ci95": list(np.quantile(boot, [0.025, 0.975])),
        }

    tags = [size + "-u10000-s71" for size in SIZES]
    datatags = [f"20k-u{n}-s71" for n in DATA]
    shallow = "20k-u1000-shallow-s71"
    comparisons = {}
    for t in tags[1:] + datatags[::2]:
        comparisons["10K 20K params to " + t] = compare(select(tags[0]), select(t))
    comparisons["mixed minus shallow D>3"] = compare(
        *[
            [r for r in select(t) if r["depth"] is not None and r["depth"] > 3]
            for t in (shallow, datatags[0])
        ],
    )
    challenge = records(root / "deep-native/trajectories.jsonl.gz")
    for seed in (71, 113):
        medium = f"1m-u10000-s{seed}"
        big = f"10m-u10000-s{seed}"
        comparisons[f"10M minus 1M, seed {seed}"] = compare(select(medium), select(big))
    comparisons["100K minus 10K training graphs, 1M parameters"] = compare(
        select(tags[2]), select("1m-u100000-s71")
    )
    for base, shallow_model in (
        (datatags[0], shallow),
        ("100k-u10000-s113", "100k-u10000-shallow-s113"),
    ):
        comparisons[f"deep challenge mixed minus shallow {base}"] = compare(
            select(shallow_model, rows=challenge), select(base, rows=challenge)
        )
    for seed in (71, 113):
        for cap in (16, 32):
            x, y = [
                [
                    r
                    for r in all_windows
                    if r["model"] == f"prior-subset-end-{seed}-w{c}"
                    and r["policy"] == "autonomous"
                ]
                for c in (8, cap)
            ]
            comparisons[f"window8 to {cap} seed{seed}"] = compare(x, y)

    with gzip.open(next((root / "data").glob("test-*.jsonl.gz")), "rt") as f:
        metadata = {w["uid"]: w for line in f for w in [json.loads(line)]}
    for r in raw:
        if r["budget"] != 64 or r["policy"] != "autonomous":
            continue
        w = metadata[r["uid"]]
        d = w["depth"]
        for axis, bin_name in (
            (
                "initial_nodes",
                "3–8"
                if w["n"] <= 8
                else "9–16"
                if w["n"] <= 16
                else "17–20"
                if w["n"] <= 20
                else ">20",
            ),
            ("effective_rule_types", str(len(w["rules"]))),
            (
                "depth_bin",
                "Unknown"
                if d is None
                else "0"
                if not d
                else "2–3"
                if d <= 3
                else "4–6"
                if d <= 6
                else "7+",
            ),
        ):
            cases[r["model"], axis, bin_name].append(r)

    def write(path, rows):
        with path.open("w") as f:
            writer = csv.DictWriter(f, rows[0], lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)

    write(
        root / "complexity.csv",
        [
            {
                "model": t,
                "axis": a,
                "group": g,
                "structures": len({v["uid"] for v in rs}),
                "saturation": average(rs, "exact"),
                "coverage": average(rs, "new_rows", "ref_new")
                if sum(r["ref_new"] for r in rs)
                else None,
            }
            for (t, a, g), rs in sorted(cases.items())
        ],
    )
    common_time = []
    for left, right in itertools.pairwise(tags):
        timed = []
        for t in (left, right):
            timed.append(
                {(r["uid"], r["seed"], r["trial"]): r for r in select(t, rows=timer)}
            )
        if timed[0].keys() != timed[1].keys():
            raise ValueError("unpaired timing cohort")
        common = [
            (a, timed[1][k])
            for k, a in timed[0].items()
            if a["exact"] and timed[1][k]["exact"]
        ]
        common_time.append(
            {
                "left": left,
                "right": right,
                "all_pairs": len(timed[0]),
                "shared_exact_pairs": len(common),
                "structures": len({a["uid"] for a, b in common}),
                "median_wall_ratio_right_over_left": float(
                    np.median([b["seconds"] / a["seconds"] for a, b in common])
                )
                if common
                else None,
            }
        )
    write(root / "same-terminal-time.csv", common_time)
    keys = (
        "model",
        "width",
        "layers",
        "heads",
        "parameters",
        "parameters_connected",
        "available_states",
        "available_targets",
        "training_states",
        "unique_full_targets",
        "exposures",
        "end_exposures",
        "optimizer_steps",
        "training_seconds",
        "tokens_per_second",
        "train_ce",
        "validation_ce",
        "device",
    )
    write(root / "training.csv", [{k: v[k] for k in keys} for v in stats.values()])
    (root / "paired-differences.json").write_text(json.dumps(comparisons, indent=2))
    fig, axes = plt.subplots(2, 3, figsize=(14.5, 8.2), layout="constrained")

    def plot(ax, x, y, label=None):
        ax.plot(x, y, marker="o", ms=5, lw=1.8, label=label)

    x = [stats[t]["parameters"] for t in tags]
    for p in ("autonomous", "fixed"):
        plot(
            axes[0, 0],
            x,
            [100 * average(select(t, p=p), "exact") for t in tags],
            f"{p} seed 71",
        )
        plot(
            axes[0, 1],
            DATA,
            [100 * average(select(t, p=p), "exact") for t in datatags],
            f"20K params, {p}",
        )
    for p, mark in (("autonomous", "s"), ("fixed", "v")):
        axes[0, 0].scatter(
            x,
            [
                100 * average(select(t.replace("s71", "s113"), p=p), "exact")
                for t in tags
            ],
            marker=mark,
            facecolors="none",
            edgecolors="black",
            label=f"{p} seed 113",
            s=34,
        )
    large_data = [10000, 100000]
    plot(
        axes[0, 1],
        large_data,
        [100 * average(select(f"1m-u{n}-s71"), "exact") for n in large_data],
        "1M params, autonomous",
    )
    for t, label in (
        (shallow, "1K shallow, 20K params"),
        (datatags[0], "1K mixed, 20K params"),
        (tags[-1], "10K mixed, 10M params"),
    ):
        bins = ("0", "2–3", "4–6", "7+", "Unknown")
        plot(
            axes[0, 2],
            list(bins),
            [100 * average(cases[t + "-w8", "depth_bin", g], "exact") for g in bins],
            label,
        )
    plot(
        axes[1, 0],
        x,
        [100 * average(select(t), "new_rows", "ref_new") for t in tags],
        "Coverage",
    )
    plot(
        axes[1, 0],
        x,
        [100 * average(select(t), "early") for t in tags],
        "Premature END",
    )
    plot(
        axes[1, 0],
        x,
        [100 * average(select(t), "source_incomplete") for t in tags],
        "Unsaturated close",
    )
    plot(axes[1, 1], x, [average(select(t, rows=timer), "ops", "paid") for t in tags])
    plot(
        axes[1, 2], x, [average(select(t, rows=timer), "ops", "seconds") for t in tags]
    )
    for ax, title, xlabel, ylabel in zip(
        axes.flat,
        (
            "Parameter scaling",
            "Data scaling",
            "Shallow-to-deep transfer",
            "Coverage and exits",
            "Paid efficiency (timing panel)",
            "Wall-clock efficiency (timing panel)",
        ),
        (
            "Model parameters",
            "Training initial structures",
            "Certified test depth",
            "Model parameters",
            "Model parameters",
            "Model parameters",
        ),
        (
            "Exact saturation (%)",
            "Exact saturation (%)",
            "Exact saturation (%)",
            "Percent",
            "Effective ops / paid Cell",
            "Effective ops / second",
        ),
        strict=True,
    ):
        ax.set(title=title, xlabel=xlabel, ylabel=ylabel)
        ax.grid(alpha=0.22)
        if xlabel != "Certified test depth":
            ax.set_xscale("log")
        if ax.get_legend_handles_labels()[1]:
            ax.legend(fontsize=8)
    fig.suptitle(
        "RipSat calculus · 64 paid cap · 500K complete Cell exposures per model",
        fontsize=15,
    )
    fig.savefig(root / "reasoning-curves.png", dpi=165)
    plt.close(fig)
    composition = records(root / "composition-native/trajectories.jsonl.gz")
    with gzip.open(root / "composition-data/test.jsonl.gz", "rt") as f:
        rule_counts = {w["uid"]: len(w["rules"]) for w in map(json.loads, f)}
    by_rules = defaultdict(list)
    for record in composition:
        count = rule_counts[record["uid"]]
        band = "2–4" if count <= 4 else "5–6" if count <= 6 else "7–8"
        by_rules[record["model"], record["policy"], band].append(record)
    write(
        root / "composition.csv",
        [
            {
                "model": model,
                "policy": policy,
                "rules": band,
                "worlds": len({r["uid"] for r in rs}),
                "exact": sum(r["exact"] for r in rs),
                "trajectories": len(rs),
                "saturation": average(rs, "exact"),
                "coverage": average(rs, "new_rows", "ref_new"),
                "early_end": average(rs, "early"),
                "unsaturated_close": average(rs, "source_incomplete"),
            }
            for (model, policy, band), rs in sorted(by_rules.items())
        ],
    )
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2), layout="constrained")
    for tag in tags:
        if select(tag, rows=challenge):
            depths = [7, 8, 9, 10]
            plot(
                axes[0],
                ["7", "8", "9", "10–12"],
                [
                    100
                    * average(
                        [
                            r
                            for r in select(tag, rows=challenge)
                            if min(r["depth"], 10) == d
                        ],
                        "exact",
                    )
                    for d in depths
                ],
                tag.split("-")[0],
            )
        plot(
            axes[1],
            ["2–4", "5–6", "7–8"],
            [
                100 * average(by_rules[tag + "-w8", "autonomous", band], "exact")
                for band in ("2–4", "5–6", "7–8")
            ],
            tag.split("-")[0],
        )
    for ax, title, xlabel in zip(
        axes,
        ("Held-out long chains", "Mixed differentiation and integration"),
        ("Certified DEPTH", "Distinct productive rule types"),
        strict=True,
    ):
        ax.set(
            title=title, xlabel=xlabel, ylabel="Exact saturation (%)", ylim=(-3, 103)
        )
        ax.grid(alpha=0.25)
        ax.legend(fontsize=8)
    fig.savefig(root / "transfer-curves.png", dpi=165)
    plt.close(fig)
    return comparisons


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    summarize(p.parse_args().root)
