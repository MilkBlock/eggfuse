"""Pinned release inventory and verified JSONL reads. All data stays outside the source tree."""

import gzip
import hashlib
import json
import re
from typing import Optional
from io import BytesIO
from pathlib import Path
from typing import NamedTuple

from .retention import check_retention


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


def _integer(n, minimum=0):
    return type(n) is int and n >= minimum


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _check_counts(counts, issued):
    stages = {"candidates", "receiver_calls", "cross_round_duplicates", "selected", "productive"}
    if (
        not isinstance(counts, dict)
        or not stages.issubset(counts)
        or not all(_text(k) and _integer(n) for k, n in counts.items())
        or not counts["candidates"] >= counts["selected"] >= counts["productive"] >= issued
    ):
        raise ValueError("invalid issue counts")
    # Probe failures precede the independent replay and duplicate filters.
    failed = sum(n for k, n in counts.items() if k.startswith("probe/"))
    excluded = sum(n for k, n in counts.items() if k.startswith("rejected/"))
    excluded += counts.get("repeat_cell", 0) + counts.get("repeat_ancestry", 0)
    if (
        counts["selected"] != counts["productive"] + failed
        or counts["productive"] != issued + excluded
    ):
        raise ValueError("unaccounted issue decisions")


def _check_prior(issue):
    request = issue["request"]
    if "prefer_unseen" not in request and "ranking_prior" not in request and "marginal" not in issue:
        return
    prior = request.get("ranking_prior")
    marginal = issue.get("marginal")
    if (
        type(request.get("prefer_unseen")) is not bool
        or request.get("finish_pair") is not True
        or request.get("eligibility") != "visible"
        or not isinstance(prior, dict)
        or prior.keys() != {"first_seen_order", "world", "native", "count"}
        or not _integer(prior["count"], 1)
        or prior["count"] > 1024
        or not isinstance(marginal, dict)
        or marginal.keys() != {"outside_prior", "charged", "paths", "cost_pin"}
        or not _integer(marginal["outside_prior"])
        or not 0 <= issue["issued"] - marginal["outside_prior"] <= prior["count"]
        or not _integer(marginal["charged"], issue["positions"])
        or not 2 * issue["counts"]["selected"] <= marginal["charged"] <= 15 * issue["counts"]["selected"]
        or not all(
            re.fullmatch("[0-9a-f]{64}", value)
            for value in (prior["world"], prior["native"], prior["first_seen_order"],
                          marginal["paths"], marginal["cost_pin"])
        )
    ):
        raise ValueError("invalid cross-batch ranking evidence")


def _check_series(issue):
    counts, issued = issue["counts"], issue["issued"]
    request = issue["request"]
    if (
        not isinstance(request, dict)
        or not all(_integer(request[k]) for k in ("seed", "coverage_seed"))
        or not all(_integer(request[k], 1) for k in ("rounds", "trials", "draws"))
        or not _text(request["program"])
        or any(k in request and not _text(request[k]) for k in ("prefix", "eligibility"))
        or ("prefer_novel" in request and type(request["prefer_novel"]) is not bool)
        or (
            "cross_checks" in request
            and (
                not _integer(request["cross_checks"])
                or request["cross_checks"] > 4
                or request["cross_checks"]
                and request.get("eligibility") != "visible"
            )
        )
        or (
            "cross_panel" in request
            and (
                type(request["cross_panel"]) is not bool
                or request["cross_panel"]
                and not request.get("cross_checks")
            )
        )
        or any(
            flag in request and (
                type(request[flag]) is not bool
                or (request[flag] and request.get(dependency) is not True)
            )
            for flag, dependency in (("reserve_first","prefer_novel"), ("protect_pairs","reserve_first"),
                                     ("finish_pair","protect_pairs"), ("complete_third","finish_pair"))
        )
        or ("complete_third" in request and (
            request.get("prefix") != "tuples" or request["program"] != "sum-divisors"
            or request["complete_third"] and request.get("eligibility") != "visible"
        ))
        or counts["selected"] > request["draws"]
        or counts["receiver_calls"] > request["rounds"] * request["trials"]
    ):
        raise ValueError("invalid issue request")

    arity = issue["arity"]
    if (
        not isinstance(arity, dict)
        or not all(
            isinstance(k, str) and re.fullmatch(r"0|[1-9][0-9]*", k) and _integer(n, 1)
            for k, n in arity.items()
        )
        or sum(arity.values()) != issued
        or not _integer(issue["positions"], issued)
        or not _integer(issue["refs"])
        or sum(int(k) * n for k, n in arity.items()) != issue["refs"]
    ):
        raise ValueError("inconsistent terminal arity or positions")

    _check_modes(issue["draws"], issue["third"], arity, issued)
    _check_prior(issue)
    check_retention(issue)


def _check_modes(draws, third, arity, issued):
    if (
        not isinstance(draws, dict)
        or draws.keys() != {"all", "fork", "late"}
        or not all(_integer(n) for n in draws.values())
        or not draws["late"] <= draws["fork"] <= draws["all"] == issued
        or draws["fork"] > issued - arity.get("0", 0)
        or draws["late"] > sum(n for k, n in arity.items() if int(k) >= 2)
        or 1 in (draws["fork"], draws["late"])
    ):
        raise ValueError("inconsistent issue draw modes")

    # Third-slot prefixes fix the first two choices. Each branching prefix
    # needs at least one extra row, and two rows eligible for a later draw.
    # Rows may also differ only at a fourth or subsequent slot.
    three = sum(n for k, n in arity.items() if int(k) >= 3)
    prefixes, branching = third["prefixes"], third["branching"]
    if (
        not _integer(prefixes)
        or not _integer(branching)
        or bool(three) != bool(prefixes)
        or branching > prefixes
        or prefixes + branching > three
        or 2 * branching > draws["late"]
        # Identical full three-parent invocations were removed before signing.
        or (not branching and arity.get("3", 0) > prefixes)
    ):
        raise ValueError("inconsistent third-slot prefixes")


def segments_with_issuances(releases, issuances):
    """Independent issue keys cannot join a published denominator."""
    series_fields = {"draws", "positions", "refs", "arity", "request", "third", "summary"}
    result = dict(releases)
    for name, issue in issuances.items():
        try:
            hashes = ["sha256", "bank", "evidence", "order", "program"]
            # Only the original shard predates per-mode quality metadata.
            series = name != "Fresh-EggCC" or not series_fields.isdisjoint(issue)
            if series:
                hashes.append("summary")
            if (
                name in result
                or not re.fullmatch("Fresh-[A-Za-z0-9-]+", name)
                or any(
                    issue[k] is not None
                    for k in ("release", "training_exposure", "independent_validation")
                )
                or not re.fullmatch("[0-9a-f]{40}", issue["revision"])
                or not all(re.fullmatch("[0-9a-f]{64}", issue[k]) for k in hashes)
                or not _text(issue["label"])
                or not _text(issue["created"])
                or not _integer(issue["issued"], 1)
            ):
                raise ValueError("invalid identity or training role")
            _check_counts(issue["counts"], issue["issued"])
            if series:
                _check_series(issue)
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"inconsistent issuance: {name}: {exc}") from exc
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
