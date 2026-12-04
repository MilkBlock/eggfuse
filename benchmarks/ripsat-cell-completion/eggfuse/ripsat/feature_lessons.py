"""Read advanced-feature lesson records using only the Python standard library."""

import gzip
import json
import re
from pathlib import Path


def _count(value):
    return type(value) is int and value >= 0


def _validate_stage(stage, level):
    if not isinstance(stage, dict) or type(stage.get("level")) is not int or stage["level"] != level:
        raise ValueError(f"Expected stage level {level}")
    if not isinstance(stage.get("initial"), list):
        raise ValueError("Expected initial fact rows")
    digest = stage.get("terminal_sha256")
    if not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{64}", digest):
        raise ValueError("Invalid terminal_sha256")
    if not isinstance(stage.get("feature_entrypoint"), str) or not stage["feature_entrypoint"].strip():
        raise ValueError("Missing feature entrypoint")
    if type(stage.get("abi_enabled")) is not bool:
        raise ValueError("Expected boolean abi_enabled")
    if not _count(stage.get("opportunities")):
        raise ValueError("Expected a nonnegative verified opportunity count")

    receipt = stage.get("receipt")
    if not isinstance(receipt, dict) or receipt.get("initial") != stage["initial"] or receipt.get("terminal_sha256") != digest:
        raise ValueError("Receipt initial facts or terminal fingerprint disagree")
    verified = receipt.get("verified_opportunities")
    if not _count(verified) or verified != stage["opportunities"]:
        raise ValueError("Receipt verified_opportunities disagrees")
    declared = receipt.get("entries_enabled")
    if isinstance(declared, dict) and declared and all(type(v) is bool for v in declared.values()):
        declared = all(declared.values())
    if declared is not stage["abi_enabled"]:
        raise ValueError("Receipt entries_enabled disagrees")

    autonomous = stage.get("autonomous")
    if not isinstance(autonomous, dict) or not {"status", "attempts", "successes"} <= autonomous.keys():
        raise ValueError("Missing autonomous measurement fields")
    attempts, successes = autonomous["attempts"], autonomous["successes"]
    if autonomous["status"] == "unmeasured":
        if attempts is not None or successes is not None:
            raise ValueError("Unmeasured autonomy requires null counts")
    elif autonomous["status"] == "measured":
        if not _count(attempts) or not _count(successes) or successes > attempts:
            raise ValueError("Invalid measured autonomous counts")
    else:
        raise ValueError("Unknown autonomous measurement status")


def load_feature_lessons(path):
    """Load an eggfuse.feature-full-lessons/v1 JSON or .json.gz file.

    Validate the recorded evidence fields. Independently replaying a feature
    requires the runtime entrypoint named by its stage. The returned document
    includes offline receipts and labels and is intended for data preparation.
    """
    path = Path(path)
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8") as stream:
        document = json.load(stream)
    if not isinstance(document, dict) or document.get("schema") != "eggfuse.feature-full-lessons/v1":
        raise ValueError("Unsupported feature lesson schema")
    if not isinstance(document.get("lessons"), list):
        raise ValueError("Expected a lessons array")
    for lesson in document["lessons"]:
        if not isinstance(lesson, dict) or not isinstance(lesson.get("feature"), str) or not lesson["feature"].strip():
            raise ValueError("Missing feature name")
        if not isinstance(lesson.get("playgrounds"), list):
            raise ValueError("Expected a playgrounds array")
        for level, stage in enumerate([lesson.get("dl"), *lesson["playgrounds"]]):
            try:
                _validate_stage(stage, level)
            except ValueError as exc:
                raise ValueError(f"{lesson['feature']} level {level}: {exc}") from exc
    return document
