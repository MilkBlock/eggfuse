"""Produce a deterministic read-only report from signed local ABI Doc slices and a pinned metric."""
import argparse
import hashlib
import json
import sys
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from replay.inventory import SEGMENTS
from replay.releases import checked_records

METRIC_SHA = "dc84ddaf5aa681ee80f8b3be706d7a9cf5d4ed2cfad60071c5e5402894efe06e"


def pinned_metric(path):
    """Use the reviewed, dependency-free metric from the EggFuse checkout without the training SDK."""
    source = path.read_bytes()
    if hashlib.sha256(source).hexdigest() != METRIC_SHA:
        raise ValueError("unexpected ds_projected_forks.py source")
    module = {"__name__": "ds_projected_forks"}
    exec(compile(source, str(path), "exec"), module)
    return module["audit"]


def selections(folder):
    files = {k: folder / (k + ".jsonl.gz") for k in SEGMENTS}
    for name, seg in SEGMENTS.items():
        if files[name].is_file():
            yield name, {name: files[name]}
            if seg.ancestors and all(files[a].is_file() for a in seg.ancestors):
                yield name + "+", {a: files[a] for a in (*seg.ancestors, name)}


def records(inputs):
    for name, path in inputs.items():
        segment = SEGMENTS[name]
        n = 0
        for kind, row, _ in checked_records(path, segment):
            if kind == "sample":
                n += 1
                yield row
        if n != segment.count:
            raise ValueError("wrong size: " + name)


def report(folder, metric):
    result = {}
    for name, inputs in selections(folder):
        data = metric(records(inputs))
        data["sources"] = {n: SEGMENTS[n].sha256 for n in inputs}
        result[name] = data
    if not result:
        raise ValueError("no signed input")
    return {"sha256": METRIC_SHA, "scopes": result}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("metric", type=Path)
    args = parser.parse_args()
    print(json.dumps(report(args.folder, pinned_metric(args.metric)), indent=2))
