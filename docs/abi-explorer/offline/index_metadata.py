"""Emit a fresh-replay-index/1 manifest from verified static projections.

python3 -IB offline/index_metadata.py /ABS/kept.json INDEX_SHA256 /ABS/GZIP_DIR \
    /ABS/SUMMARY_DIR GZIP_MANIFEST_SHA256

Input pins are the same as for index_export.py. Never load a replay catalog
or use an existing inventory as a source of counts.
"""

from collections import Counter, defaultdict
import gzip
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sys
import zlib

if __package__:
    from . import index_export
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import index_export
    sys.path.pop(0)


def _statistics(data):
    """Count eligible rows, once per filter, over the exact retained scope."""
    arity, rules = Counter(), set()
    choices = defaultdict(lambda: defaultdict(list))
    with gzip.GzipFile(fileobj=BytesIO(data), mode="rb") as stream:
        for line_number, line in enumerate(stream):
            record = json.loads(line)
            if record[0] != "sample":
                continue
            row = record[1]
            refs = tuple(row["refs"])
            arity[len(refs)] += 1
            rules.add(row["rule"])
            # replay.samples uses the prior tape (group), not the current Run.
            root = (row["group"], row["kind"], row["rule"])
            for i, address in enumerate(refs):
                choices[root, refs[:i]][address].append(line_number)

    fork, late, third = set(), set(), set()
    for (_, prefix), options in choices.items():
        if len(options) < 2:
            continue
        for witnesses in options.values():
            fork.update(witnesses)
            if prefix:
                late.update(witnesses)
            if len(prefix) == 2:
                third.update(witnesses)
    return dict(
        draws=dict(all=sum(arity.values()), fork=len(fork), late=len(late)),
        shape=dict(three=sum(n for width, n in arity.items() if width >= 3), fork3=len(third)),
        arity={str(width): arity[width] for width in sorted(arity)},
        refs=sum(width * n for width, n in arity.items()),
        rules=len(rules),
    )


def _read_json(path, expected):
    return json.loads(index_export._pinned(path, expected), object_pairs_hook=index_export._fields)


def display_request(summary):
    """Keep the scope and order evidence. The list of ranking keys stays offline."""
    request = summary["request"]
    if "ranking_prior" not in request and "prefer_unseen" not in request:
        return request
    prior = request["ranking_prior"]
    keys = prior["ancestries"]
    index_export.require(
        prior.keys() == {"world", "native", "first_seen_order", "ancestries"}
        and type(request.get("prefer_unseen")) is bool
        and request.get("finish_pair") is True and request.get("eligibility") == "visible"
        and all(prior[k] == summary["signature"][k] for k in ("world", "native"))
        and index_export._sha(prior["first_seen_order"])
        and type(keys) is list and 0 < len(keys) <= 1024
        and all(index_export._sha(k) for k in keys) and sorted(set(keys)) == keys,
        "invalid prior identity or ranking keys",
    )
    reduced = {k: prior[k] for k in ("first_seen_order", "world", "native")}
    return dict(request, ranking_prior=dict(reduced, count=len(keys)))


def metadata(index_path, index_sha256, gzip_dir, summary_dir, manifest_sha256):
    """Bind the exact gzip bytes and the contributing bank positions to the index."""
    data = index_export.export(index_path, index_sha256, gzip_dir, summary_dir, manifest_sha256)
    stats = _statistics(data)
    # Recheck the same pins when retrieving fields absent from the projections.
    index = _read_json(index_path, index_sha256)
    union = index["union"]
    index_export.require(
        0 < stats["draws"]["all"] == union["dual_unique"], "empty or inconsistent replay scope"
    )
    sources = []
    for batch in index["batches"]:
        if not batch["keep"]:
            continue
        summary = _read_json(summary_dir / (batch["study"] + ".json"), batch["sha256"])
        sources.append(dict(
            summary=batch["sha256"],
            request=display_request(summary),
            **{k: batch[k] for k in ("bank", "order", "evidence", "issued", "revision", "keep")},
        ))
    return dict(
        version="fresh-replay-index/1",
        published=False,
        release=None,
        training_authority=False,
        training_exposure=None,
        independent_validation=None,
        index=index_sha256,
        sha256=sha256(data).hexdigest(),
        order=union["first_seen_order"],
        program=index["scope"]["program"],
        world=index["scope"]["world"],
        studies=len(index["batches"]),
        counts={k: union[k] for k in ("raw_issued", "unique_cells", "dual_unique")},
        **stats,
        sources=sources,
    )


if __name__ == "__main__":
    if len(sys.argv) != 6:
        raise SystemExit("Expected /ABS/kept.json INDEX_SHA256 /ABS/GZIP_DIR /ABS/SUMMARY_DIR GZIP_MANIFEST_SHA256")
    try:
        result = metadata(Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3]), Path(sys.argv[4]), sys.argv[5])
        print(json.dumps(result, indent=2, allow_nan=False))
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, OSError, EOFError, zlib.error):
        raise SystemExit("Invalid or incompatible pinned fresh projections") from None
