"""Separate, unpublished read-only scope over selected positions in signed banks."""

import json
import re
from pathlib import Path

from .releases import ALL_SEGMENTS, Segment

NAME = "Fresh-Union"


def _pin(value):
    return isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value)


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
        or meta["studies"] < len(batches)
        or not 0 < totals["dual_unique"] <= totals["unique_cells"] <= totals["raw_issued"]
    ):
        raise ValueError("invalid private inventory scope")
    seen = set()
    for batch in batches:
        indices = batch["keep"]
        if (
            not all(_pin(batch[k]) for k in ("summary", "order", "bank", "evidence"))
            or batch["bank"] in seen
            or not indices
            or indices != sorted(set(indices))
            or any(type(i) is not int or not 0 <= i < batch["issued"] for i in indices)
            or not re.fullmatch("[0-9a-f]{40}", batch["revision"])
        ):
            raise ValueError("invalid signed index positions")
        seen.add(batch["bank"])
        slots.extend((batch, i) for i in indices)
    if len(slots) != totals["dual_unique"] or meta["draws"]["all"] != len(slots):
        raise ValueError("retained positions do not reconcile")
    return tuple(slots)


def require_row(row, source, index, meta):
    if (
        row["index"] != index
        or row["world"] != meta["world"]
        or row["program"] != meta["program"]
        or any(row[k] != source[k] for k in ("bank", "evidence", "order", "revision"))
    ):
        raise ValueError("signed inventory membership mismatch")


META = json.loads(Path(__file__).with_name("inventory.json").read_bytes())
POSITIONS = inventory(META)
if NAME in ALL_SEGMENTS:
    raise ValueError("inventory is not a new release or a single issuance")
SEGMENTS = {
    **ALL_SEGMENTS,
    NAME: Segment(len(POSITIONS), None, None, "跨批去重 · 未发布", META["sha256"]),
}
