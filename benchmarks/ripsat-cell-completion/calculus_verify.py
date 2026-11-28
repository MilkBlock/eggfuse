"""Read-back audit: exact pre-END native boundary, independent initial graph and split identities."""

import argparse
import gzip
import json
import os
import subprocess
import tempfile
from collections import Counter
from pathlib import Path

from calculus_public import public_frames
from corpus_graphs import canonical, native_rows, runtime_rows
from native_receiver import receiver
from pattern_preview import CALCULUS


def audit(root, worker):
    pre = CALCULUS.read_text().split("\n;; Local input\n")[0]
    seen_i = set()
    seen_o = {}
    counts = Counter()
    with (
        tempfile.TemporaryDirectory() as td,
        receiver(worker, root / "program.json") as (run, frames),
    ):
        tmp = Path(td)
        proc = subprocess.Popen(
            [worker, root / "program.json", tmp / "capture"],
            stdin=-1,
            stdout=-1,
            text=True,
            env={**os.environ, "EGGFUSE_REPLAY_FIELD_VALUES": "1"},
        )
        try:
            for split in ("test", "validation", "train"):
                with gzip.open(root / f"{split}.jsonl.gz", "rt") as f:
                    for line in f:
                        w = json.loads(line)
                        ir = w["initial"]
                        (tmp / "init.egg").write_text(pre + "\n" + w["entry"] + "\n")
                        subprocess.run(
                            ["egglog", "--to-json", "init.egg"],
                            cwd=tmp,
                            check=True,
                            capture_output=True,
                            timeout=15,
                        )
                        orig = native_rows(json.loads((tmp / "init.json").read_text()))
                        if canonical(orig, pin_boundaries=True) != canonical(
                            runtime_rows(ir), pin_boundaries=True
                        ):
                            raise ValueError("changed entry")
                        proc.stdin.write(json.dumps(ir) + "\n")
                        proc.stdin.flush()
                        t = json.loads(proc.stdout.readline())
                        n = t["frames"][-1]["run"] - 1
                        q = run(
                            ir, [r for r in t["requests"] if r["run"] <= n], through=n
                        )
                        if (
                            t["changed"][-1]
                            or q["final"] != t["final"]
                            or t["final"] != w["final"]
                            or q["unused"]
                        ):
                            raise ValueError(
                                "END label on unfinished or different graph"
                            )
                        if (
                            list(
                                public_frames(
                                    map(json.loads, frames.read_text().splitlines())
                                )
                            )[-1]
                            != w["states"][-1]["frame"]
                        ):
                            raise ValueError("different END publication")
                        if not w["states"][-1]["end"] or any(
                            s["end"] for s in w["states"][:-1]
                        ):
                            raise ValueError("incorrect label")
                        ik = canonical(orig)
                        ok = canonical(runtime_rows(q["final"]))
                        if ik in seen_i or seen_o.setdefault(ok, split) != split:
                            raise ValueError("overlap")
                        seen_i.add(ik)
                        counts[split] += 1
        finally:
            proc.stdin.close()
            proc.wait()
    (root / "boundary-audit.json").write_text(json.dumps(counts, indent=2))
    print(counts)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    p.add_argument("worker", type=Path)
    a = p.parse_args()
    audit(a.root, a.worker)
