import argparse
import json
import os
import sys
from pathlib import Path


def positive(value):
    n = int(value)
    if n < 1:
        raise argparse.ArgumentTypeError("must be positive")
    return n


def main():
    cli = argparse.ArgumentParser(
        prog="ripsat", description="Native-verified calculus Cell Completion"
    )
    subs = cli.add_subparsers(dest="command", required=True)
    build = subs.add_parser("build-worker", help="build the native EggFuse worker")
    build.add_argument("checkout", type=Path)
    build.add_argument("build", type=Path)
    data = subs.add_parser(
        "collect", help="sample inputs, capture and independently verify closures"
    )
    data.add_argument("root", type=Path)
    for key, default in [
        ("train", 10000),
        ("validation", 64),
        ("test", 160),
        ("jobs", 1),
    ]:
        data.add_argument("--" + key, type=positive, default=default)
    data.add_argument("--worker", type=Path)
    verify = subs.add_parser(
        "verify", help="recapture native targets and check archived graphs"
    )
    verify.add_argument("root", type=Path)
    verify.add_argument(
        "--split", choices=["train", "validation", "test"], default="test"
    )
    verify.add_argument("--limit", type=positive)
    verify.add_argument("--worker", type=Path)
    tr = subs.add_parser("train", help="train the PyTorch model on verified shards")
    tr.add_argument("root", type=Path)
    tr.add_argument("output", type=Path)
    tr.add_argument("--worlds", type=positive, required=True)
    tr.add_argument("--size", choices=["20k", "100k", "1m", "10m"], default="1m")
    tr.add_argument("--exposure", type=positive, default=500000)
    tr.add_argument("--batch", type=positive, default=128)
    tr.add_argument("--device", choices=["cpu", "mps", "cuda"], default="cpu")
    tr.add_argument("--seed", type=int, default=71)
    tr.add_argument("--swanlog", type=Path)
    ev = subs.add_parser(
        "evaluate", help="execute and score a checkpoint on independent native graphs"
    )
    ev.add_argument("root", type=Path)
    ev.add_argument("checkpoint", type=Path)
    ev.add_argument("output", type=Path)
    ev.add_argument("--worker", type=Path)
    ev.add_argument("--split", choices=["train", "validation", "test"], default="test")
    ev.add_argument("--limit", type=positive)
    ev.add_argument("--budget", type=positive, default=64)
    ev.add_argument("--capacity", type=positive, default=8)
    ev.add_argument("--seed", type=int, default=193)
    ev.add_argument(
        "--policy",
        choices=[
            "autonomous",
            "fixed",
            "historical-wor",
            "historical-first",
            "factorized-random",
        ],
        default="autonomous",
    )
    viz = subs.add_parser(
        "compare", help="render initial, reference and model graphs as standalone HTML"
    )
    viz.add_argument("evaluation", type=Path, help="ripsat evaluate output directory containing comparisons.jsonl.gz")
    viz.add_argument("output", type=Path)
    viz.add_argument("--index", type=int, default=0)
    args = vars(cli.parse_args())
    command = args.pop("command")
    if command == "build-worker":
        from .native import build_worker

        print(build_worker(**args))
    elif command == "collect":
        from .data import collect

        print(collect(args.pop("root"), **args))
    elif command == "verify":
        from .data import verify

        print(json.dumps(verify(**args), indent=2))
    elif command == "train":
        if (
            args["device"] == "mps"
            and sys.platform == "darwin"
            and "TMPDIR" in os.environ
        ):
            from .device_tmp import redirect_metal_tmp

            redirect_metal_tmp()
        from .training import train

        print(train(**args))
    elif command == "evaluate":
        import torch

        from .evaluation import evaluate

        torch.set_num_threads(2)
        print(json.dumps(evaluate(**args), indent=2))
    else:
        from .viz import read_comparison, visualize

        try:
            row = read_comparison(args["evaluation"], args["index"])
        except (FileNotFoundError, NotADirectoryError) as exc:
            cli.error(f"expected comparisons.jsonl.gz in the output directory of 'ripsat evaluate': {exc.filename}")
        print(visualize(row["world"], row["completion"], args["output"]))
