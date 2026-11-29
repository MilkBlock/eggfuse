"""Full-width calculus scaling on nested, independently certified native worlds."""

import argparse
import os
import subprocess
import sys
from pathlib import Path

# Foundation selects its compiler temp directory when torch is imported.
if (
    __name__ == "__main__"
    and sys.platform == "darwin"
    and "mps" in sys.argv
    and "TMPDIR" in os.environ
):
    from reasoning_device_tmp import redirect_metal_tmp

    redirect_metal_tmp()

from eggfuse.ripsat.training import (
    SHAPES,
    load as load,
    prepare as prepare,
    loss_for as loss_for,
    fit as _fit,
)


def fit(args):
    def start_tracker(out):
        return subprocess.Popen(
            [
                Path.home() / ".local/share/cell-tracking/venv/bin/python",
                args.swan,
                "journal",
                "--path",
                out / "live.jsonl",
                "--logdir",
                os.environ["CELL_SWANLOG"],
            ]
        )

    args.start_tracker = start_tracker
    return _fit(args)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    p.add_argument("swan", type=Path)
    p.add_argument("size", choices=list(SHAPES))
    p.add_argument("worlds", type=int)
    p.add_argument("--shallow", action="store_true")
    p.add_argument("--historical", action="store_true")
    p.add_argument("--seed", type=int, default=71)
    p.add_argument("--device", choices=["cpu", "mps"], default="cpu")
    p.add_argument("--batch", type=int, default=128)
    p.add_argument("--exposure", type=int, default=500000)
    fit(p.parse_args())
