"""Attach offline, pinned Native controls only to the matching signed replay."""

import hashlib
import json
from itertools import product

# A second, isolated study observed both exchanges after sealing the same order.
PINS = {"Fresh-Relations": "cd3d8559ae0da6da7a52d9676f9296a02e70a2a5fa88ac07fb3417913b741835"}


def _require(value):
    if not value:
        raise ValueError("inconsistent Native control evidence")


def _project(pair, row):
    panel = pair["panel"]
    truth = panel["structural"]
    observations = pair["outcomes"]
    size = pair["choices"]
    paid = pair["paid_each"]
    _require(
        pair["width"] == 2
        and len(observations) == 4
        and pair["rule"] == row["rule"]
        and pair["run"] == row["run"]
        and row["sizes"][-2:] == [size, size]
        and pair["fixed_final_witness"] is True
        and panel["varying"] == [1, 2]
        and panel["unresolved"] == 0
        and truth["joint"] is True
        and truth["complete_menu"] is True
        and truth["complete_truth"] is False
        and truth["domain"] == size**2
        and truth["unobserved"] == size**2 - 4
    )
    a, b = observations[:2]
    _require(a["receipt"] == row["receipt"] and a["final"] == b["final"])
    outcomes = []
    addresses = {}
    for i, obs in enumerate(observations):
        ok = i < 2
        _require(
            obs["positive_prefix"] is True
            and obs["accepted"] == paid - int(not ok)
            and obs["rejected"] == ({} if ok else {"binding": 1})
            and (obs["terminal_credit"] > 0 if ok else obs["terminal_credit"] == 0)
            and len(obs["ids"]) == 2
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
    options = [set(slot) for slot in zip(a["ids"], b["ids"], strict=True)]
    _require(
        outcomes[0]["refs"] == row["refs"]
        and len(set(addresses.values())) == len(addresses)
        and all(len(s) == 2 for s in options)
        and {tuple(x["ids"]) for x in outcomes} == set(product(*options))
    )
    return dict(choices=size, outcomes=outcomes)


def panels(folder, name, rows):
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
