"""Separate, unpublished read-only scopes over selected positions in signed banks."""

import json
import re
from pathlib import Path
from typing import NamedTuple

from .releases import ALL_SEGMENTS, Segment

NAME = "Fresh-Union"
EXPANDED = "Fresh-Expanded"
AUDIT = "Fresh-Audit"
SCOPES = (
    (NAME, "inventory.json"),
    (EXPANDED, "expanded.json"),
    (AUDIT, "audit.json"),
    ("Fresh-Append", "all39.json"),
    ("Fresh-PairFirst", "rep39.json"),
    ("Fresh-PairPlus", "both39.json"),
    ("Fresh-Control", "control42.json"),
    ("Fresh-Unseen", "unseen42.json"),
    ("Fresh-Combined45", "combined45.json"),
    ("Fresh-Append47", "append47.json"),
    ("Fresh-Routes", "routes47.json"),
)


class Inventory(NamedTuple):
    meta: dict
    positions: tuple


def _pin(value):
    return isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value)


def _count(value):
    return type(value) is int and value >= 0


def inventory(meta):
    batches = meta["sources"]
    totals = meta["counts"]
    slots = []
    if (
        meta["version"] != "fresh-replay-index/1"
        or meta["published"] is not False
        or meta["training_authority"] is not False
        or any(
            meta[k] is not None for k in ("release", "training_exposure", "independent_validation")
        )
        or not all(_pin(meta[k]) for k in ("index", "sha256", "order", "program", "world"))
        or not _count(meta["studies"])
        or meta["studies"] < len(batches)
        or not all(_count(totals[k]) for k in ("raw_issued", "unique_cells", "dual_unique"))
        or not 0 < totals["dual_unique"] <= totals["unique_cells"] <= totals["raw_issued"]
    ):
        raise ValueError("invalid private inventory scope")
    seen = set()
    for batch in batches:
        indices = batch["keep"]
        if (
            not all(_pin(batch[k]) for k in ("summary", "order", "bank", "evidence"))
            or batch["bank"] in seen
            or not isinstance(batch["request"], dict)
            or not _count(batch["issued"])
            or not indices
            or any(type(i) is not int or not 0 <= i < batch["issued"] for i in indices)
            or indices != sorted(set(indices))
            or not re.fullmatch("[0-9a-f]{40}", batch["revision"])
        ):
            raise ValueError("invalid signed index positions")
        seen.add(batch["bank"])
        slots.extend((batch, i) for i in indices)
    draws, shape, arity = meta["draws"], meta["shape"], meta["arity"]
    if (
        len(slots) != totals["dual_unique"]
        or draws.keys() != {"all", "fork", "late"}
        or shape.keys() != {"three", "fork3"}
        or not all(_count(v) for v in (*draws.values(), *shape.values(), meta["refs"], meta["rules"]))
        or not draws["late"] <= draws["fork"] <= draws["all"] == len(slots)
        or shape["fork3"] > min(draws["late"], shape["three"])
        or not all(re.fullmatch(r"0|[1-9][0-9]*", k) and _count(v) and v for k, v in arity.items())
        or sum(arity.values()) != len(slots)
        or sum(int(k) * v for k, v in arity.items()) != meta["refs"]
        or sum(v for k, v in arity.items() if int(k) >= 3) != shape["three"]
        or not 0 < meta["rules"] <= len(slots)
    ):
        raise ValueError("retained positions do not reconcile")
    return tuple(slots)


def require_row(row, source, index, meta):
    if (
        type(row["index"]) is not int
        or row["index"] != index
        or row["world"] != meta["world"]
        or row["program"] != meta["program"]
        or any(row[k] != source[k] for k in ("bank", "evidence", "order", "revision"))
    ):
        raise ValueError("signed inventory membership mismatch")


def load_inventories(folder):
    """A missing optional manifest disables only its own scope. Invalid pins must fail closed."""
    result = {}
    for name, filename in SCOPES:
        path = folder / filename
        if name != NAME and not path.exists():
            continue
        if name in ALL_SEGMENTS:
            raise ValueError("inventory is not a new release or a single issuance")
        meta = json.loads(path.read_bytes())
        try:
            result[name] = Inventory(meta, inventory(meta))
        except (AttributeError, KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"invalid inventory manifest: {name}") from exc
    return result


INVENTORIES = load_inventories(Path(__file__).parent)
# Existing callers use these names for the original Fresh-Union receipt only.
META, POSITIONS = INVENTORIES[NAME]
SEGMENTS = dict(ALL_SEGMENTS)
for name, scope in INVENTORIES.items():
    SEGMENTS[name] = Segment(
        len(scope.positions), None, None, "跨批去重 · 未发布", scope.meta["sha256"]
    )
