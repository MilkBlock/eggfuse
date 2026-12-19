"""Resolve published scopes and Binding continuations without a database."""

import json
import secrets
from collections import defaultdict
from typing import NamedTuple

from .native_panel import panels
from .projection import project
from .releases import ISSUANCES, checked_records
from . import inventory
from .inventory import SEGMENTS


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


class Samples:
    """Immutable-after-load index over the available own and inherited release rows."""

    def __init__(self, folder):
        self.frames, self.tables, self.samples, self.channels = {}, {}, {}, {}
        self.panels = {}
        self.roots = defaultdict(list)
        self.meta, self.scopes, self.members = {}, {}, {}
        for name in SEGMENTS:
            path = folder / (name + ".jsonl.gz")
            if path.is_file():
                self._load(path, name)
        for name in self.channels:
            self._add_scope(name, [name])
            parents = SEGMENTS[name].ancestors
            if parents and all(p in self.channels for p in parents):
                self._add_scope(name + "+", (*parents, name))

    def _load(self, path, name):
        segment = SEGMENTS[name]
        scope = inventory.INVENTORIES.get(name)
        positions = []
        for kind, key, value in checked_records(path, segment):
            if kind != "sample":
                index = self.frames if kind == "frame" else self.tables
                if index.setdefault(key, value) != value:
                    raise ValueError(f"conflicting {kind} for {key}")
                continue
            row = key
            if scope is not None:
                if len(positions) >= len(scope.positions):
                    raise ValueError(f"unexpected additional inventory row in {name}")
                batch, index = scope.positions[len(positions)]
                inventory.require_row(row, batch, index, scope.meta)
            if name in ISSUANCES:
                receipt = ISSUANCES[name]
                if row["index"] != len(positions) or any(
                    row[key] != receipt[key]
                    for key in ("bank", "program", "evidence", "revision", "order")
                ):
                    raise ValueError("unverified issuance identity")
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
        if len(positions) != segment.count:
            raise ValueError(f"{name} requires {segment.count} views")
        self.panels.update(
            panels(
                folder=path.parent,
                name=name,
                rows=((uid, json.loads(self.samples[uid].line)[1]) for uid in positions),
            )
        )
        self.channels[name] = positions
        self.meta[name] = {
            "count": segment.count,
            "pool": segment.pool,
            "release": segment.release,
            "label": segment.label,
            "sha256": segment.sha256,
        }

        if scope is not None:
            self.meta[name]["inventory"] = {
                k: scope.meta[k] for k in ("index", "order", "studies", "counts")
            }
        if name in ISSUANCES:
            self.meta[name]["issuance"] = ISSUANCES[name]

    def _siblings(self, scope, root):
        members = self.members[scope]
        return [
            (uid, refs)
            for uid, refs in self.roots[root]
            if self.samples[uid].release in members
        ]

    def _add_scope(self, scope, names):
        self.members[scope] = frozenset(names)
        pool = [uid for name in names for uid in self.channels[name]]
        three = [uid for uid in pool if len(self.samples[uid].refs) >= 3]
        fork, late, fork3 = [], [], []
        for root in dict.fromkeys(self.samples[uid].root for uid in pool):
            entries = self._siblings(scope, root)
            if len(entries) < 2:
                continue
            # Draw eligibility and the displayed branches must use the very same witness set.
            tree = continuations(entries)
            for uid, refs in entries:
                last = next(
                    (i for i in reversed(range(len(refs))) if len(tree[refs[:i]]) > 1),
                    -1,
                )
                if last >= 0:
                    fork.append(uid)
                if last >= 1:
                    late.append(uid)
                # A later fork alone does not establish a third-slot alternative.
                if len(refs) >= 3 and len(tree[refs[:2]]) > 1:
                    fork3.append(uid)
        draws = {"all": pool, "fork": fork, "late": late}
        shapes = {"three": three, "fork3": fork3}
        self.scopes[scope] = {**draws, **shapes}
        meta = self.meta[names[-1]]
        combined = len(names) > 1
        meta["combined" if combined else "own"] = {k: len(v) for k, v in draws.items()}
        meta["shapeCombined" if combined else "shapeOwn"] = {k: len(v) for k, v in shapes.items()}
        if "inventory" in meta:
            expected = inventory.INVENTORIES[scope].meta
            if meta["own"] != expected["draws"] or meta["shapeOwn"] != expected["shape"]:
                raise ValueError(f"inventory draw counts differ in {scope}")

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
        result = project(
            uid, record.release, source, ports, self.tables[source["program"]], options
        )
        if record.release in inventory.INVENTORIES:
            manifest = inventory.INVENTORIES[record.release].meta
            batch = next(b for b in manifest["sources"] if b["bank"] == source["bank"])
            result["origin"] = {k: batch[k] for k in ("request", "summary")}
        if uid in self.panels:
            result["nativePanel"] = self.panels[uid]
        return result
