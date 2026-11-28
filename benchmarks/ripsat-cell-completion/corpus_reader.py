"""Read split shards and reconstruct the public pre-request Node Tokens for Teacher Forcing."""

from collections import defaultdict
import gzip
import json
from pathlib import Path
import sqlite3


def worlds(path, split="train"):
    """Only read committed shards; an interrupted producer can leave an uncommitted file."""
    root = Path(path).resolve()
    with sqlite3.connect(
        (root / "index.sqlite3").as_uri() + "?mode=ro", uri=True
    ) as db:
        shards = db.execute(
            "SELECT DISTINCT shard FROM worlds WHERE split=? ORDER BY shard", (split,)
        )
        for (name,) in shards:
            with gzip.open(root / name, "rb") as fp:
                for row in fp:
                    yield json.loads(row)


def completions(world, *, positive_only=True):
    """Yield (public observation, verified complete target) in native issue order.

    Each observation is restricted to data available at this replay position.
    Set positive_only=False to include accepted intermediate and zero-gain requests.
    """
    by_run = defaultdict(list)
    for request in world["requests"]:
        by_run[request["run"]].append(request)
    positive = {uid for uid, n in world["credit"]["origins"] if n > 0}
    live = {}
    issued = []
    for frame in world["frames"]:
        for a in frame["retired"]:
            live.pop((a["token"], a["op"]), None)
        fields = {
            (a["token"], a["op"], ver): vals
            for a, ver, vals in frame["observed_fields"]
        }
        for a, r in frame["updates"]:
            k = a["token"], a["op"]
            live[k] = (
                k,
                r["version"],
                r["table"],
                fields[(*k, r["version"])],
                r["hashes"],
            )
        ports = tuple(live.values())
        for request in by_run.pop(frame["run"], []):
            for ref in request["parents"]:
                a = ref["address"]
                if live[a["token"], a["op"]][1] != ref["version"]:
                    raise ValueError("target points outside current public version")
            target = (
                request["rule"],
                tuple(
                    (p["address"]["token"], p["address"]["op"], p["version"])
                    for p in request["parents"]
                ),
            )
            if not positive_only or request["token"] in positive:
                yield (
                    dict(
                        ports=ports,
                        epoch=frame["epoch"],
                        run=frame["run"],
                        issued=tuple(issued),
                    ),
                    target,
                )
            issued.append((frame["run"], request["token"], target))
    if by_run:
        raise ValueError("missing native publication frame")


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser()
    p.add_argument("directory", type=Path)
    p.add_argument("--split", default="train", choices=["train", "validation", "test"])
    p.add_argument(
        "--egg", action="store_true", help="print the standalone native sample"
    )
    args = p.parse_args()
    w = next(
        w for w in worlds(args.directory.resolve(), args.split) if w["positive_tokens"]
    )
    if args.egg:
        from check_purified import SCHEDULE

        source = args.directory / "recipe" / "math-20-purified-v1.egg"
        prefix = source.read_text().split("\n;; Local input\n")[0]
        print(prefix, w["entry"], SCHEDULE, sep="\n")
        raise SystemExit(0)
    state, target = next(completions(w))
    print(
        json.dumps(
            dict(
                entry=w["entry"],
                input_id=w["input_id"],
                run=state["run"],
                public_ports=len(state["ports"]),
                rule_and_parents=target,
            ),
            indent=2,
        )
    )
