"""Index signed local releases. No access to the training runtime or databases."""

import gzip
import hashlib
import json
import secrets
from collections import defaultdict
from io import BytesIO
from typing import NamedTuple

from projection import project

# Each segment is a signed release, not the deduplicated pool or an exposure log.
SEGMENTS = {
    "DS1": (18593, 23070, "79600b67", "发布库"),
    "DS1-grid": (224, 23294, "bfdc932f", "递归分叉增量"),
    "DS2-P": (81713, 104783, "74145380", "Primitive 增量"),
    "DS2-H": (31712, 136495, "15089a9f", "Higher 增量"),
}
# Digests of the exact local gzip artifacts, in addition to release pins at export.
EXPORT_DIGESTS = {
    "DS1-grid": "2d8e1ddb7319b55d33d265ef58a02952da642f1b68b032994a65d90b638ee5e8",
    "DS1": "1569b9b43d7573ab26cf752c94c73b6d68008db84eb364ee06028749cbba587c",
    "DS2-H": "09a1af59853ec9c3beb6a6b6e31117a221651a35a00b61185e9858fd3b4bd7c8",
    "DS2-P": "c86fefc4ef88f59e24a114c1172f72c172092e490da21f399d69331669a1ca1a",
}
ANCESTORS = {"DS1": [], "DS1-grid": ["DS1"], "DS2-P": ["DS1"], "DS2-H": ["DS1", "DS2-P"]}


class Record(NamedTuple):
    release: str
    line: bytes
    root: tuple
    refs: tuple


def continuations(entries):
    """Map each exact parent prefix to observed next addresses and witness IDs."""
    result = defaultdict(lambda: defaultdict(list))
    for uid, refs in entries:
        for i, address in enumerate(refs):
            result[refs[:i]][address].append(uid)
    return result


def checked_records(path, name):
    """Parse the same bytes that were hashed. Retain large frames encoded until requested."""
    payload = path.read_bytes()
    if hashlib.sha256(payload).hexdigest() != EXPORT_DIGESTS[name]:
        raise ValueError(f"file differs from the verified export for {name}")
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


class Samples:
    """Immutable-after-load index over the available own and inherited release rows."""

    def __init__(self, folder):
        self.frames, self.tables, self.samples, self.channels = {}, {}, {}, {}
        self.roots = defaultdict(list)
        self.meta, self.scopes, self.members = {}, {}, {}
        for name in SEGMENTS:
            path = folder / (name + ".jsonl.gz")
            if path.is_file():
                self._load(path, name)
        for name in self.channels:
            self._add_scope(name, [name])
            parents = ANCESTORS[name]
            if parents and all(p in self.channels for p in parents):
                self._add_scope(name + "+", parents + [name])

    def _load(self, path, name):
        expected, pool, release, label = SEGMENTS[name]
        positions = []
        for kind, key, value in checked_records(path, name):
            if kind != "sample":
                index = self.frames if kind == "frame" else self.tables
                if index.setdefault(key, value) != value:
                    raise ValueError(f"conflicting {kind} for {key}")
                continue
            row = key
            uid = f"{name}.{row['part'][:16]}.{row['offset']}"
            if (
                uid in self.samples
                or row["frame"] not in self.frames
                or row["program"] not in self.tables
            ):
                raise ValueError("unresolved or duplicate sample " + uid)
            # Group includes program, initial state and prior tape. Higher rule includes template and layout.
            root = (row["group"], row["kind"], row["rule"])
            refs = tuple(row["refs"])
            self.samples[uid] = Record(name, value, root, refs)
            self.roots[root].append((uid, refs))
            positions.append(uid)
        if len(positions) != expected:
            raise ValueError(f"{name} requires {expected} views")
        self.channels[name] = positions
        self.meta[name] = {
            "count": expected,
            "pool": pool,
            "release": release,
            "label": label,
            "sha256": EXPORT_DIGESTS[name],
        }

    def _siblings(self, scope, root):
        members = self.members[scope]
        return [(uid, refs) for uid, refs in self.roots[root] if self.samples[uid].release in members]

    def _add_scope(self, scope, names):
        self.members[scope] = frozenset(names)
        pool = [uid for name in names for uid in self.channels[name]]
        fork, late = [], []
        for root in dict.fromkeys(self.samples[uid].root for uid in pool):
            entries = self._siblings(scope, root)
            if len(entries) < 2:
                continue
            # Draw eligibility and the displayed branches must use the very same witness set.
            tree = continuations(entries)
            for uid, refs in entries:
                last = next((i for i in reversed(range(len(refs))) if len(tree[refs[:i]]) > 1), -1)
                if last >= 0:
                    fork.append(uid)
                if last >= 1:
                    late.append(uid)
        self.scopes[scope] = {"all": pool, "fork": fork, "late": late}
        self.meta[names[-1]]["combined" if len(names) > 1 else "own"] = {
            k: len(v) for k, v in self.scopes[scope].items()
        }

    def sample(self, scope, mode, uid, exclude=""):
        # The filter controls random draws. Following an earlier branch may change later eligibility.
        choices = self.scopes[scope][mode]
        if not uid:
            if not choices:
                raise ValueError("empty selection")
            uid = secrets.choice(choices)
            while len(choices) > 1 and uid == exclude:
                uid = secrets.choice(choices)
        record = self.samples[uid]
        if record.release not in self.members[scope]:
            raise ValueError("wrong release")
        source = json.loads(record.line)[1]
        ports = json.loads(self.frames[source["frame"]])[2]
        tree = continuations(self._siblings(scope, record.root))
        options = [tree[record.refs[:i]] for i in range(len(record.refs))]
        return project(uid, record.release, source, ports, self.tables[source["program"]], options)
