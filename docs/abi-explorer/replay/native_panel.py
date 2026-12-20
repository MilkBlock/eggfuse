"""Attach offline, pinned Native controls only to the matching signed replay."""

import hashlib
import json
from itertools import product

PINS = {
    "Fresh-Direct": "ffccc171176363055a1875c3f18eabd4e2fa56ea8f7d42ef2450eefb2e29bd24",
    "Fresh-Tail": "dc20fb21035c35e8566940530b99b6cd7d6c88d2a018c717c98ce12ec7584de6",
    # A second, isolated study observed both exchanges after sealing the same order.
    "Fresh-Relations": "cd3d8559ae0da6da7a52d9676f9296a02e70a2a5fa88ac07fb3417913b741835",
    "Fresh-Tuples": "6040b8bc522f3974e87583f84accd4c37255d9fd75df2cc3cc4ac9e939723972",
    "Fresh-Same90": "292fa735df7cdb08fb965e5cddc25320deb6b882972d0e3af2a66a9027222d1b",
}


def _require(value):
    if not value:
        raise ValueError("inconsistent Native control evidence")


def _outcomes(pair, varying):
    """Check a full two-by-two exchange while retaining all fixed REF positions."""
    panel = pair["panel"]
    truth = panel["structural"]
    observations = pair["outcomes"]
    size = pair["choices"]
    paid = pair["paid_each"]
    _require(
        len(observations) == 4
        and panel["varying"] == varying and panel["unresolved"] == 0
        and truth["joint"] is True and truth["complete_menu"] is True
        and truth["complete_truth"] is False
        and truth["domain"] == size ** pair["width"]
        and truth["unobserved"] == truth["domain"] - 4
    )
    outcomes = []
    addresses = {}
    for i, obs in enumerate(observations):
        ok = i < 2
        _require(
            obs["positive_prefix"] is True
            and obs["accepted"] == paid - int(not ok)
            and obs["rejected"] == ({} if ok else {"binding": 1})
            and (obs["terminal_credit"] > 0 if ok else obs["terminal_credit"] == 0)
            and len(obs["ids"]) == pair["width"]
        )
        refs = []
        for idx, address in zip(obs["ids"], obs["refs"], strict=True):
            _require(len(address) == 3 and type(idx) is int and 0 <= idx < size)
            ref = "(" + ",".join(map(str, address)) + ")"
            _require(addresses.setdefault(idx, ref) == ref)
            refs.append(ref)
        outcomes.append(
            dict(
                ids=obs["ids"],
                refs=refs,
                accepted=ok,
                credit=obs["terminal_credit"],
                final=obs["final"],
            )
        )
    a, b = outcomes[:2]
    options = [set(slot) for slot in zip(a["ids"], b["ids"], strict=True)]
    _require(
        len(set(addresses.values())) == len(addresses)
        and [i for i, slot in enumerate(options, 1) if len(slot) == 2] == varying
        and {tuple(x["ids"]) for x in outcomes} == set(product(*options))
    )
    return outcomes


def _project(pair, row):
    size = pair["choices"]
    _require(
        pair["width"] == 2
        and pair["rule"] == row["rule"]
        and pair["run"] == row["run"]
        and row["sizes"][-2:] == [size, size]
        and pair["fixed_final_witness"] is True
    )
    outcomes = _outcomes(pair, [1, 2])
    a, b = pair["outcomes"][:2]
    _require(a["receipt"] == row["receipt"] and a["final"] == b["final"])
    _require(outcomes[0]["refs"] == row["refs"])
    return dict(choices=size, outcomes=outcomes)


def _issued_rows(data, rows):
    """Join by source index. The two bank positions need not be adjacent or in probe order."""
    decisions = {d["index"]: d for d in data["decisions"]}
    _require(len(decisions) == len(data["decisions"]) and all(type(i) is int for i in decisions))
    issued = {}
    for index, (uid, row) in enumerate(rows):
        source = row["source_index"]
        draw = decisions.get(source)
        _require(
            type(source) is int and source not in issued and draw is not None
            and type(draw.get("index_in_bank")) is int and type(row["index"]) is int
            and draw.get("index_in_bank") == row["index"] == index
            and draw["diagnostic"] == "productive" and "excluded" not in draw
            and draw["publication"] == row["publication"]
            and draw["key"][0] == row["group"]
            and all(row[k] == data[k] for k in ("bank", "evidence", "revision", "order"))
            and all(row[k] == data["signature"][k] for k in ("world", "program"))
            and row["source_id"] == data["signature"]["source"]
        )
        issued[source] = (uid, row)
    _require(len(issued) == data["issued"])
    _require(issued.keys() == {i for i, d in decisions.items() if "index_in_bank" in d})
    excluded = {i for i, d in decisions.items() if d.get("excluded") == "repeat_ancestry"}
    return issued, excluded


def _tuple_panels(data, rows):
    return _paired_panels("Fresh-Tuples", data, rows)


def _paired_panels(name, data, rows):
    """Require both positive bank positions before exposing a switchable control."""
    binary = name == "Fresh-Same90"
    clock = 12 if name == "Fresh-Tail" else 9
    varying = [1, 2] if binary else [3, 4]
    probe = data["cross"]
    _require(
        data["status"] == "VERIFIED_SHARD"
        and data["independent_validation"] is None and probe["independent_validation"] is None
        and probe["confirmed_rejections"] == probe["attempted"] == len(probe["pairs"])
        and probe["same_final_rejections"] == int(binary)
    )
    issued, excluded = _issued_rows(data, rows)
    if binary:
        _require(not excluded and len(issued) == 4 and len(probe["pairs"]) == 2)
        _require({(p["rule"], p["run"]) for p in probe["pairs"]} == {(90, 11), (91, 7)})
    result = {}
    for pair in probe["pairs"]:
        panel = pair["panel"]
        size = pair["choices"]
        fixed = binary and pair["rule"] == 90
        width = 2 if binary else 5
        _require(
            (binary or (pair["rule"] == 105 and pair["run"] == clock))
            and pair["width"] == width and pair["identical_positive_finals"] is fixed
            and pair["productive_witness"] is True and pair["fixed_final_witness"] is (True if fixed else None)
            and pair["crossed_slot"] == varying[0] and panel["combinations"] == 4
            and panel["productive"] == panel["rejected_binding"] == 2
        )
        outcomes = _outcomes(pair, varying)
        a, b, c, d = pair["outcomes"]
        _require(
            (a["final"] == b["final"]) == fixed and a["index"] != b["index"]
            and type(a["index"]) is int and type(b["index"]) is int
            and c["index"] is None and d["index"] is None
        )
        # Both endpoints of one probe were excluded by ancestry deduplication.
        if a["index"] in excluded and b["index"] in excluded:
            continue
        _require(a["index"] in issued and b["index"] in issued)
        endpoints = [issued[a["index"]], issued[b["index"]]]
        left, right = (row for _, row in endpoints)
        _require(all(left[k] == right[k] for k in ("group", "frame", "prefix_receipt", "kind")))
        if binary:
            _require(bool(left["goal"]) and bool(right["goal"]) and (left["goal"] == right["goal"]) == fixed)
        for i, (uid, row) in enumerate(endpoints):
            _require(
                uid not in result and row["rule"] == pair["rule"] and row["run"] == pair["run"]
                and row["sizes"][-width:] == [size] * width
                and row["receipt"] == pair["outcomes"][i]["receipt"]
                and row["refs"] == outcomes[i]["refs"]
            )
            # Reverse the two positives and their corresponding crosses for the second replay.
            result[uid] = dict(
                sha256=PINS[name], choices=size, varying=varying, fixedFinal=fixed,
                outcomes=[outcomes[j] for j in ((1, 0, 3, 2) if i else (0, 1, 2, 3))],
            )
            if binary:
                result[uid]["bothSigned"] = True
    _require(result)
    return result


def panels(folder, name, rows):
    # These orders start with complete banks. Never project an incomplete
    # bank's probe, or reuse a control from a different representative.
    complete = {
        "Fresh-Routes": ("Fresh-Direct", "Fresh-Tail", "Fresh-Same90"),
        "Fresh-Append47": ("Fresh-Tail",),
    }
    if name in complete:
        from .releases import ISSUANCES
        positions = list(rows)
        result = {}
        for source in complete[name]:
            bank = ISSUANCES[source]["bank"]
            members = [(uid, r) for uid, r in positions if r["bank"] == bank]
            _require(len(members) == ISSUANCES[source]["issued"])
            found = panels(folder, source, members)
            _require(result.keys().isdisjoint(found))
            result.update(found)
        return result
    reordered = name in ("Fresh-PairFirst", "Fresh-PairPlus")
    if reordered:
        name = "Fresh-Same90"
    if name not in PINS:
        return {}
    path = folder / (name + ".native.json")
    if not path.is_file():
        return {}
    raw = path.read_bytes()
    _require(hashlib.sha256(raw).hexdigest() == PINS[name])
    data = json.loads(raw)
    probe = data["cross"]
    _require(
        probe["version"] == "ds_native_cross/2"
        and probe["probe_only"] is True
        and probe["training_authority"] is False
        and probe["model"] is None
        and probe["complete_truth"] is False
        and data["training_exposure"] is None
        and data["release"] is None
    )
    if name == "Fresh-Tuples":
        return _tuple_panels(data, rows)
    if name in ("Fresh-Direct", "Fresh-Tail"):
        _require(data["request"]["prefix"] == ("tuple_tail" if name == "Fresh-Tail" else "tuple_scan"))
        return _paired_panels(name, data, rows)
    if name == "Fresh-Same90":
        if reordered:
            rows = [(uid, r) for uid, r in rows if r["bank"] == data["bank"]]
        return _paired_panels(name, data, rows)
    eligible = {
        p["outcomes"][0]["index"]: p
        for p in probe["pairs"]
        if p.get("fixed_final_witness") is True and p["width"] == 2
    }
    decisions = {d["index_in_bank"]: d for d in data["decisions"] if "index_in_bank" in d}
    result = {}
    for uid, row in rows:
        pair = eligible.get(row["source_index"])
        if pair is None:
            continue
        draw = decisions[row["index"]]
        _require(
            draw["index"] == row["source_index"]
            and draw["publication"] == row["publication"]
            and data["order"] == row["order"]
            and data["signature"]["world"] == row["world"]
            and data["signature"]["program"] == row["program"]
        )
        result[uid] = dict(sha256=PINS[name], **_project(pair, row))
    _require(result)
    return result
