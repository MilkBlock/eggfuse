"""Inventory the exact structures and verify every persisted training target and gzip member."""

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import hashlib
import json
from pathlib import Path
import sqlite3
import zlib

from corpus_reader import completions


def histogram(c):
    return dict(sorted(c.items()))


def audit_shard(args):
    root, name = args
    counts = Counter()
    rules, arities, dep, opcodes = Counter(), Counter(), Counter(), Counter()
    structure = hashlib.sha256()
    payload = (root / name).read_bytes()
    pos = 0
    while pos < len(payload):
        member = zlib.decompressobj(16 + zlib.MAX_WBITS)
        # Individual records are small. Chunking avoids copying the entire
        # remaining shard for every gzip member.
        start = pos
        parts = []
        while not member.eof:
            chunk = payload[pos : pos + 16384]
            if not chunk:
                raise ValueError(f"truncated gzip record in {name}")
            parts.append(member.decompress(chunk))
            pos += len(chunk) - len(member.unused_data)
        w = json.loads(b"".join(parts))
        gains = dict(w["credit"]["origins"])
        positive_count = 0
        for _, (rule, parents) in completions(w):
            rules[rule] += 1
            arities[len(parents)] += 1
            positive_count += 1
        if (
            positive_count != w["positive_tokens"]
            or w["changed"][-1]
            or len(w["initial"]) > 20
        ):
            raise ValueError(f"world failed read-back: {w['input_id']}")
        if positive_count != sum(v > 0 for v in gains.values()):
            raise ValueError("missing or duplicated effective origin")
        counts["positive_tokens"] += positive_count
        counts["all_signed_tokens"] += len(w["requests"])
        counts["positive_after_run_one"] += sum(
            t["run"] > 1 and gains[t["token"]] > 0 for t in w["requests"]
        )
        active_runs = {t["run"] for t in w["requests"] if gains[t["token"]] > 0}
        counts["worlds_with_multiple_productive_runs"] += len(active_runs) > 1
        counts["worlds_with_positive_after_run_one"] += any(r > 1 for r in active_runs)
        counts["uncredited_native_ops"] += sum(w["credit"]["uncredited"])
        counts["effective_operations"] += sum(gains.values())
        counts["worlds"] += 1
        counts["native_runs"] += len(w["changed"])
        counts["worlds_with_positive"] += bool(positive_count)
        dep[str(w["depth"]) if w["depth"] is not None else "unknown"] += 1
        opcodes.update(r["table"] for r in w["initial"])
        structure.update(
            f"{w['input_id']},{w['output_id']},{start},{pos - start}\n".encode()
        )
    return (
        name,
        hashlib.sha256(payload).hexdigest(),
        len(payload),
        structure.hexdigest(),
        counts,
        rules,
        arities,
        dep,
        opcodes,
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    parser.add_argument("--jobs", type=int, default=6)
    parser.add_argument("--required-train", type=int, default=1000000)
    a = parser.parse_args()
    root = a.directory.resolve()
    db = sqlite3.connect(root.as_uri() + "/index.sqlite3?mode=ro", uri=True)
    if db.execute("PRAGMA integrity_check").fetchone() != ("ok",):
        raise ValueError("invalid SQLite index")
    splits = ("train", "validation", "test")
    manifest = {}
    result = {}
    for split in (*splits, "all"):
        where = "" if split == "all" else "WHERE split=?"
        params = () if split == "all" else (split,)
        q = (
            "SELECT COUNT(*),SUM(positive),SUM(issued),AVG(CAST(nf AS REAL)/ni),AVG(depth),COUNT(depth),MIN(ni),MAX(ni),MAX(nf),MAX(depth) FROM worlds "
            + where
        )
        uin, tokens, issued, er, d, known, ni_min, ni_max, nf_max, d_max = db.execute(
            q, params
        ).fetchone()
        uout = db.execute("SELECT COUNT(*) FROM outputs " + where, params).fetchone()[0]
        er_hist = Counter()
        for num, den, freq in db.execute(
            "SELECT nf,ni,COUNT(*) FROM worlds " + where + " GROUP BY nf,ni", params
        ):
            er_hist[num / den] += freq

        def percentile(p):
            mass = 0
            for value in sorted(er_hist):
                mass += er_hist[value]
                if mass >= uin * p:
                    return value

        result[split] = dict(
            ER_median=percentile(0.5),
            ER_p95=percentile(0.95),
            Uin=uin,
            Uout=uout,
            DR=uout / uin,
            ER=er,
            DEPTH=d,
            depth_known=known,
            depth_unknown=uin - known,
            positive_tokens=tokens,
            all_signed_tokens=issued,
            initial_min=ni_min,
            initial_max=ni_max,
            final_max=nf_max,
            depth_max=d_max,
            by_source_expression={
                donor: {"inputs": n, "positive_tokens": positive}
                for donor, n, positive in db.execute(
                    "SELECT donor,COUNT(*),SUM(positive) FROM worlds "
                    + where
                    + " GROUP BY donor",
                    params,
                )
            },
        )
    if result["train"]["positive_tokens"] < a.required_train:
        raise ValueError("training quota not yet reached")
    if db.execute(
        "SELECT 1 FROM worlds w JOIN outputs o ON w.output=o.k WHERE w.split!=o.split LIMIT 1"
    ).fetchone():
        raise ValueError("closure split overlap")
    # Each indexed path is relative to the corpus directory and addresses a gzip member.
    runs = {}
    for name, ik, ok, offset, size in db.execute(
        "SELECT shard,k,output,offset,length FROM worlds ORDER BY shard,offset"
    ):
        h = runs.setdefault(name, hashlib.sha256())
        h.update(
            f"{hashlib.sha256(ik).hexdigest()},{hashlib.sha256(ok).hexdigest()},{offset},{size}\n".encode()
        )
    if set(runs) != {p.name for p in root.glob("*.jsonl.gz") if p.stat().st_size}:
        raise ValueError("missing or extra nonempty shard")
    total = {s: [Counter() for _ in range(5)] for s in splits}
    with ProcessPoolExecutor(max_workers=a.jobs) as pool:
        for name, digest, size, content, *counters in pool.map(
            audit_shard, [(root, n) for n in runs], chunksize=4
        ):
            if runs[name].hexdigest() != content:
                raise ValueError(f"record/index discrepancy: {name}")
            manifest[name] = dict(sha256=digest, bytes=size)
            for c, new in zip(total[name.split("-")[0]], counters):
                c.update(new)
    total["all"] = [sum((total[s][i] for s in splits), Counter()) for i in range(5)]
    for s, (counts, rule, arity, depths, ops) in total.items():
        r = result[s]
        for key in ("positive_tokens", "all_signed_tokens"):
            if counts[key] != r[key]:
                raise ValueError("index/token total mismatch")
        if counts["worlds"] != r["Uin"]:
            raise ValueError("index/world count mismatch")
        r.update(
            counts,
            positive_by_rule=histogram(rule),
            positive_by_arity=histogram(arity),
            depth_histogram=histogram(depths),
            input_ops=histogram(ops),
        )
    result["collection"] = {
        s: json.loads(c) for s, c in db.execute("SELECT split,counters FROM progress")
    }
    result["artifact_bytes"] = sum(v["bytes"] for v in manifest.values())
    manifest_path = root / "shards.sha256.json"
    staging = manifest_path.with_suffix(".tmp")
    staging.write_text(json.dumps(manifest, indent=2) + "\n")
    staging.replace(manifest_path)
    (root / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(
        json.dumps(
            {
                s: {
                    k: result[s][k]
                    for k in (
                        "Uin",
                        "Uout",
                        "ER",
                        "DEPTH",
                        "DR",
                        "positive_tokens",
                        "depth_unknown",
                    )
                }
                for s in (*splits, "all")
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
