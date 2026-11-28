"""Independent egglog verification with original RipenInput slot identities pinned."""

import argparse
from concurrent.futures import ProcessPoolExecutor
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import time

from check_purified import FILE, SCHEDULE
from corpus_graphs import canonical, native_rows, runtime_rows


def verify(args):
    directory, name, scratch = args
    raw = (directory / name).read_bytes()
    records = [json.loads(line) for line in gzip.decompress(raw).splitlines()]
    with tempfile.TemporaryDirectory(dir=scratch) as folder:
        tmp = Path(folder)
        prefix = tmp / "base.egg"
        prefix.write_text(FILE.read_text().split("\n;; Local input\n")[0] + "(push)\n")
        paths = [prefix]
        for idx, row in enumerate(records):
            entry = tmp / f"i{idx}.egg"
            closure = tmp / f"o{idx}.egg"
            entry.write_text("(pop)\n(push)\n" + row["entry"] + "\n")
            closure.write_text(SCHEDULE + "\n")
            paths.extend([entry, closure])
        subprocess.run(
            ["egglog", "--to-json", "--max-calls-per-function", "100000", *paths],
            cwd=tmp,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            check=True,
            timeout=120,
        )
        for idx, row in enumerate(records):
            for prefix, key in [("i", "initial"), ("o", "final")]:
                observed = native_rows(
                    json.loads((tmp / f"{prefix}{idx}.json").read_bytes())
                )
                if canonical(observed, pin_boundaries=True) != canonical(
                    runtime_rows(row[key]), pin_boundaries=True
                ):
                    raise ValueError(
                        f"{name}:{idx} {key}: interface-preserving graph mismatch"
                    )
    return name, dict(sha256=hashlib.sha256(raw).hexdigest(), worlds=len(records))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    parser.add_argument("scratch", type=Path)
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--follow", action="store_true")
    a = parser.parse_args()
    path = a.directory / "interface-replay.json"
    seen = json.loads(path.read_text()) if path.exists() else {}
    with ProcessPoolExecutor(max_workers=a.jobs) as pool:
        while True:
            plan = [
                p.name
                for p in sorted(a.directory.glob("*.jsonl.gz"))
                if p.name not in seen and p.stat().st_size
            ]
            for i, (name, result) in enumerate(
                pool.map(verify, [(a.directory, n, a.scratch) for n in plan])
            ):
                seen[name] = result
                if i % 32 == 0 or i == len(plan) - 1:
                    tmp = path.with_suffix(".tmp")
                    tmp.write_text(json.dumps(seen) + "\n")
                    tmp.replace(path)
            if not a.follow or (a.directory / "shards.sha256.json").exists():
                expected = json.loads((a.directory / "shards.sha256.json").read_bytes())
                if set(expected) - set(seen):
                    continue
                if {k: r["sha256"] for k, r in seen.items()} != {
                    k: r["sha256"] for k, r in expected.items()
                }:
                    raise ValueError("interface replay manifest differs from corpus")
                print(
                    sum(r["worlds"] for r in seen.values()),
                    "interface-preserving native replays passed",
                )
                break
            time.sleep(5)


if __name__ == "__main__":
    main()
