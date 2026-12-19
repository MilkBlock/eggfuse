"""Pinned release inventory and verified JSONL reads. All data stays outside the source tree."""

import gzip
import hashlib
import json
from io import BytesIO
from typing import NamedTuple


class Segment(NamedTuple):
    count: int  # Signed rows in this segment.
    pool: int  # Published size after the separate training merge and deduplication.
    release: str
    label: str
    sha256: str  # Digest of the local gzip export.
    ancestors: tuple = ()  # All inherited segments, in publication order.


SEGMENTS = {
    "DS1": Segment(
        18593,
        23070,
        "79600b67",
        "发布库",
        "1569b9b43d7573ab26cf752c94c73b6d68008db84eb364ee06028749cbba587c",
        (),
    ),
    "DS1-grid": Segment(
        224,
        23294,
        "bfdc932f",
        "递归分叉增量",
        "2d8e1ddb7319b55d33d265ef58a02952da642f1b68b032994a65d90b638ee5e8",
        ("DS1",),
    ),
    "DS2-P": Segment(
        81713,
        104783,
        "74145380",
        "Primitive 增量",
        "c86fefc4ef88f59e24a114c1172f72c172092e490da21f399d69331669a1ca1a",
        ("DS1",),
    ),
    "DS2-H": Segment(
        31712,
        136495,
        "15089a9f",
        "Higher 增量",
        "09a1af59853ec9c3beb6a6b6e31117a221651a35a00b61185e9858fd3b4bd7c8",
        ("DS1", "DS2-P"),
    ),
}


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
