"""Build split-disjoint calculus worlds with native closure certificates and published labels."""

import argparse
import gzip
import hashlib
import json
import os
import random
import subprocess
import tempfile
from collections import Counter
from pathlib import Path

from calculus_public import public_frames
from check_purified import SCHEDULE
from corpus_graphs import canonical, depth, native_rows, runtime_rows
from native_receiver import receiver
from pattern_preview import CALCULUS, initial_rows, term


def entries(seed):
    rng = random.Random(seed)
    while True:
        x, y = (
            ("RipenInput", rng.randrange(100000)),
            ("RipenInput", rng.randrange(100000, 200000)),
        )
        diff = rng.choice([True, False])
        body = (rng.choice(["Cos", "Sin"]), x)
        for _ in range(rng.randint(1, 6)):
            side = rng.choice(
                [x, y, ("Cos", x), ("Sin", y), body, ("Sin", x), ("Cos", y)]
            )
            op = rng.choice(["Add", "Mul"] if diff else ["Add", "Sub"])
            body = (op, body, side) if rng.randrange(2) else (op, side, body)
        # Include initially saturated inputs, some still containing a calculus operator.
        if rng.random() < 0.14:
            yield [body if rng.randrange(2) else ("Diff", x, ("Div", body, y))]
        else:
            yield [("Diff", x, body) if diff else ("Integral", body, x)]


def build(program, worker, root):
    pre = CALCULUS.read_text().split("\n;; Local input\n")[0]
    root.mkdir(exist_ok=False, parents=True)
    (root / "program.json").write_bytes(program.read_bytes())
    inputs, owners = set(), {}
    summary = {}
    with (
        tempfile.TemporaryDirectory() as scratch,
        receiver(worker, program) as (replay, _),
    ):
        tmp = Path(scratch)
        (tmp / "close.egg").write_text(SCHEDULE)
        teacher = subprocess.Popen(
            [worker, program, tmp / "teach"],
            stdin=-1,
            stdout=-1,
            text=True,
            env={**os.environ, "EGGFUSE_REPLAY_FIELD_VALUES": "1"},
        )
        try:
            for split, seed, limit in [
                ("test", 40391, 96),
                ("validation", 50417, 64),
                ("train", 67991, 768),
            ]:
                count = Counter()
                levels = Counter()
                er = 0.0
                with gzip.open(root / f"{split}.jsonl.gz", "wt") as out:
                    for roots in entries(seed):
                        initial = initial_rows(roots)
                        if len(initial) > 20:
                            continue
                        before = canonical(runtime_rows(initial))
                        if before in inputs:
                            continue
                        teacher.stdin.write(json.dumps(initial) + "\n")
                        teacher.stdin.flush()
                        w = json.loads(teacher.stdout.readline())
                        after = canonical(runtime_rows(w["final"]))
                        if owners.get(after, split) != split:
                            continue
                        entry = "\n".join(map(term, roots))
                        (tmp / "init.egg").write_text(pre + "\n" + entry + "\n")
                        subprocess.run(
                            [
                                "egglog",
                                "--to-json",
                                "--save-report",
                                tmp / "report",
                                "init.egg",
                                "close.egg",
                            ],
                            cwd=tmp,
                            capture_output=True,
                            check=True,
                            timeout=15,
                        )
                        reports = json.loads((tmp / "report").read_text())["iterations"]
                        ref = canonical(
                            native_rows(json.loads((tmp / "close.json").read_text())),
                            pin_boundaries=True,
                        )
                        if (
                            not reports
                            or reports[-1]["rule_set_report"]["changed"]
                            or w["changed"][-1]
                            or ref
                            != canonical(runtime_rows(w["final"]), pin_boundaries=True)
                        ):
                            raise ValueError("no independently verified closure")
                        frames = list(public_frames(w["frames"]))
                        prefix = []
                        states = []
                        for i, frame in enumerate(frames):
                            run = frame["run"]
                            tape = [r for r in w["requests"] if r["run"] == run]
                            terminal = i == len(frames) - 1
                            if terminal:
                                # Exact source fixpoint AND the state before this window already equals it.
                                q = replay(initial, prefix, through=run - 1)
                                if (
                                    q["unused"]
                                    or canonical(
                                        runtime_rows(q["final"]), pin_boundaries=True
                                    )
                                    != ref
                                ):
                                    raise ValueError(
                                        "terminal window not certified on prefix alone"
                                    )
                            ys = []
                            for t in tape:
                                if not dict(w["credit"]["origins"])[t["token"]]:
                                    continue
                                q = replay(initial, prefix + [t])
                                if q["unused"] or not dict(q["credit"]["origins"]).get(
                                    t["token"], 0
                                ):
                                    continue
                                ys.append(t)
                            if terminal and ys:
                                raise ValueError("positive terminal")
                            states.append(
                                {"frame": frame, "targets": ys, "end": terminal}
                            )
                            count["cell_targets"] += len(ys)
                            count["later_targets"] += len(ys) * (run > 1)
                            count["unknown_windows"] += int(not terminal and not ys)
                            prefix.extend(tape)
                        levels[str(depth(w))] += 1
                        er += len(runtime_rows(w["final"])) / len(
                            runtime_rows(w["initial"])
                        )
                        inputs.add(before)
                        owners[after] = split
                        count["worlds"] += 1
                        print(
                            json.dumps(
                                {
                                    "uid": hashlib.sha256(before).hexdigest(),
                                    "initial": initial,
                                    "final": w["final"],
                                    "depth": depth(w),
                                    "entry": entry,
                                    "states": states,
                                }
                            ),
                            file=out,
                        )
                        if count["worlds"] == limit:
                            break
                known = sum(v for k, v in levels.items() if k != "None")
                summary[split] = dict(
                    **count,
                    Uin=limit,
                    Uout=sum(s == split for s in owners.values()),
                    ER=er / limit,
                    DEPTH=sum(int(k) * v for k, v in levels.items() if k != "None")
                    / known,
                    depths=levels,
                )
                print(split, summary[split], flush=True)
        finally:
            teacher.stdin.close()
            teacher.wait()
    (root / "data.json").write_text(json.dumps(summary, indent=2))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for name in ("program", "worker", "root"):
        p.add_argument(name, type=Path)
    a = p.parse_args()
    build(a.program, a.worker, a.root)
