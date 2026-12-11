"""Report matched 2x2 effects from an archived CEM Native panel ledger."""
import argparse
import csv
import re
import sys
from collections import defaultdict


ARM = re.compile(r"w(\d+)-s(\d+)-(off|dynamic)-fcd([01])")
CONFIGS = (("off", "0"), ("off", "1"), ("dynamic", "0"), ("dynamic", "1"))
METRICS = ("regions", "effective", "paid", "four_goals", "canonical_complete")


def report(source, output, target_round):
    groups = defaultdict(dict)
    for row in csv.DictReader(source):
        match = ARM.fullmatch(row["arm"])
        if not match or int(row["round"]) != target_round:
            continue
        width, seed, bake, fcd = match.groups()
        if int(seed) != int(row["seed"]):
            raise ValueError(f"Inconsistent seed for {row['arm']}")
        group = groups[int(width), int(seed), row["panel"]]
        if (bake, fcd) in group:
            raise ValueError(f"Duplicate result for {row['arm']} on {row['panel']}")
        group[bake, fcd] = row

    writer = csv.writer(output)
    writer.writerow(("width", "seed", "panel", "metric", "baseline", "fcd", "bake",
                     "both", "fcd_given_bake_off", "bake_given_fcd_off",
                     "fcd_given_bake_on", "bake_given_fcd_on", "interaction"))
    for (width, seed, panel), group in sorted(groups.items()):
        if any(config not in group for config in CONFIGS):
            continue
        rows = [group[config] for config in CONFIGS]
        if len({(row["worlds"], row["params"]) for row in rows}) != 1:
            raise ValueError(f"Unmatched panel or parameter budget at {width}, {seed}, {panel}")
        for metric in METRICS:
            if any(row[metric] == "" for row in rows):
                continue
            a, b, c, d = (int(row[metric]) for row in rows)
            writer.writerow((width, seed, panel, metric, a, b, c, d,
                             b-a, c-a, d-c, d-b, d-b-c+a))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ledger", type=argparse.FileType("r"))
    parser.add_argument("--round", type=int, default=16)
    args = parser.parse_args()
    with args.ledger as source:
        report(source, sys.stdout, args.round)
