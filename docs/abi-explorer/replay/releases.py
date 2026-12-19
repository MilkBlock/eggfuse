"""Pinned release inventory and verified JSONL reads. All data stays outside the source tree."""

import gzip
import hashlib
import json
import re
from typing import Optional
from io import BytesIO
from pathlib import Path
from typing import NamedTuple


class Segment(NamedTuple):
    count: int  # Signed rows in this segment.
    pool: Optional[
        int
    ]  # Published size after the separate training merge and deduplication.
    release: Optional[str]
    label: str
    sha256: str  # Digest of the local gzip export.
    ancestors: tuple = ()  # All inherited segments, in publication order.


def segments_from(catalog):
    """Validate the versioned evidence before exposing any scope to the reader."""
    if catalog["version"] != 1:
        raise ValueError("unknown dataset catalog")
    entries = catalog["datasets"]
    result = {}
    for name, record in entries.items():
        ancestors = tuple(record["ancestors"])
        if name in ancestors or any(
            parent not in entries
            or tuple(entries[parent]["ancestors"]) != ancestors[:i]
            for i, parent in enumerate(ancestors)
        ):
            raise ValueError(f"inconsistent release lineage: {name}")
        for key in ("release", "order", "sha256", "increment"):
            if key == "increment" and key not in record:
                continue
            if not re.fullmatch("[0-9a-f]{64}", record[key]):
                raise ValueError(f"invalid {key} digest for {name}")
        pool = record["pool"]
        for n in (record["count"], pool, record["largest"]["count"]):
            if type(n) is not int or n < 1:
                raise ValueError(f"invalid inventory count for {name}")
        if record["largest"]["count"] > pool:
            raise ValueError(f"invalid largest source count for {name}")
        # The existing /datasets response uses prefixes, the catalog retains the full identity.
        result[name] = Segment(
            record["count"],
            pool,
            record["release"][:8],
            record["label"],
            record["sha256"],
            ancestors,
        )
    return result


CATALOG = json.loads(
    Path(__file__).with_name("catalog.json").read_text(encoding="utf-8")
)
SEGMENTS = segments_from(CATALOG)
ISSUANCES = json.loads(
    Path(__file__).with_name("issuances.json").read_text(encoding="utf-8")
)


def segments_with_issuances(releases, issuances):
    """Independent issue keys cannot join a published denominator."""
    result = dict(releases)
    for name, issue in issuances.items():
        if (
            name in result
            or not re.fullmatch("Fresh-[A-Za-z0-9-]+", name)
            or any(
                issue[k] is not None
                for k in ("release", "training_exposure", "independent_validation")
            )
            or not re.fullmatch("[0-9a-f]{40}", issue["revision"])
            or not all(
                re.fullmatch("[0-9a-f]{64}", issue[k])
                for k in ("sha256", "bank", "evidence", "order", "program")
            )
            or type(issue["issued"]) is not int
            or not 0 < issue["issued"] <= issue["counts"]["productive"]
        ):
            raise ValueError(f"inconsistent issuance: {name}")
        result[name] = Segment(
            issue["issued"], None, None, issue["label"], issue["sha256"]
        )
    return result


ALL_SEGMENTS = segments_with_issuances(SEGMENTS, ISSUANCES)


def checked_records(path, segment):
    """Parse the same bytes that were hashed. Retain large frames encoded until requested."""
    payload = path.read_bytes()
    if hashlib.sha256(payload).hexdigest() != segment.sha256:
        raise ValueError(f"file differs from the verified export {path.name}")
    with gzip.GzipFile(fileobj=BytesIO(payload)) as src:
        for line in src:
            if line.startswith(b'["frame",'):
                yield "frame", line.split(b'"', 4)[3].decode("ascii"), line
                continue
            record = json.loads(line)
            if record[0] == "tables":
                yield "tables", record[1], record[2]
            elif record[0] == "sample":
                yield "sample", record[1], line
            else:
                raise ValueError("unexpected export record")
