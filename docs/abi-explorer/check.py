"""Offline ABI Doc contract checks. No SQLite or training runtime is used."""

import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import parse_qsl

from replay import Samples, inventory
from replay.releases import ISSUANCES, SEGMENTS

# Published denominators in docs/abi-contracts/dataset-quality.json.
EXPECTED = {
    "DS1": (18593, 17662, 4290),
    "DS1-grid": (224, 224, 224),
    "DS1-grid+": (18817, 17886, 4514),
    "DS2-P": (81713, 73970, 52606),
    "DS2-P+": (100306, 91632, 56896),
    "DS2-H": (31712, 31712, 1088),
    "DS2-H+": (132018, 123344, 57984),
}
FRESH = "Fresh-EggCC"
FRESH_COUNTS = {"all": 18, "fork": 5, "late": 2}
MODES = ("all", "fork", "late")
SHAPES = ("three", "fork3")
EXPECTED_SHAPES = {
    "DS1": (12177, 197),
    "DS1-grid": (160, 160),
    "DS1-grid+": (12337, 357),
    "DS2-P": (51876, 15529),
    "DS2-P+": (64053, 15726),
    "DS2-H": (31680, 0),
    "DS2-H+": (95733, 15726),
    FRESH: (0, 0),
}
# A step is a one-based Token position, not the one-based REF slot.
# Zero-based release indices matched against the historical V4 pool.
PARENT_OVERLAP = {
    "10,216": ("DS1.f7cada548a4cb4a5.0", "4ff90b4798305a0709061bfe3baf6821f4543a5b1921c923e2b094216aa3acd9"),
    "10,217": ("DS1.f7cada548a4cb4a5.1", "b3c9174f288b71697d6382aca018e2dea2e575366359e92d53f1a17018e0f513"),
    "10,219": ("DS1.f7cada548a4cb4a5.3", "248923642460a6fa569d39f205b0281abc35c5c73da1344c35170e9d52cbbaf1"),
}

PINNED_BRANCHES = {
    "Fresh-Direct": ("Fresh-Direct.f85686f1ab89ca01.14", "4", 3),
    "Fresh-Tail": ("Fresh-Tail.621b3103964a8b5a.1", "4", 3),
    "Fresh-Tuples": ("Fresh-Tuples.6ae809fe6c29e6d3.4", "4", 3),
    "DS1-grid": ("DS1-grid.bd3bbe0d229603ce.31", "8", 3),
    FRESH: ("Fresh-EggCC.adc716410aa3a760.1", "3", 2),
    "Fresh-Finish": ("Fresh-Finish.fed358b4f1503a4f.1", "3", 2),
}
SIBLINGS = {
    "Fresh-Same90": ("Fresh-Same90.bc1334d068380fab.2", "2", 1),
    "Fresh-PairFirst": ("Fresh-PairFirst.bc1334d068380fab.2", "2", 1),
    "Fresh-PairPlus": ("Fresh-PairPlus.bc1334d068380fab.2", "2", 1),
}
DISTINCT_PAIR = ("Fresh-Distinct.e7a21c6e8be270ef.10", "Fresh-Distinct.e7a21c6e8be270ef.12")


UNPUBLISHED = {**ISSUANCES, **{name: scope.meta for name, scope in inventory.INVENTORIES.items()}}


def issuance_counts(name):
    if name in inventory.INVENTORIES:
        return inventory.INVENTORIES[name].meta["draws"]
    counts = FRESH_COUNTS if name == FRESH else ISSUANCES[name]["draws"]
    assert counts.keys() == set(MODES) and all(type(n) is int for n in counts.values()), name
    assert 0 <= counts["late"] <= counts["fork"] <= counts["all"] == ISSUANCES[name]["issued"], name
    return counts


def check_records(data):
    frames = {}
    starts = {}
    grid = defaultdict(set)
    count = published = 0
    for uid, record in data.samples.items():
        s = json.loads(record.line)[1]
        fid = s["frame"]
        tables = data.tables[s["program"]]
        if fid not in frames:
            frame = json.loads(data.frames[fid])
            assert frame[:2] == ["frame", fid]
            frames[fid] = {row[0] for row in frame[2]}
            assert len(frames[fid]) == len(frame[2])
            for _, table, fields in frame[2]:
                assert all(0 <= int(i) < len(tables[table][2]) for i in fields), uid
        assert set(record.refs) <= frames[fid], uid
        assert len(s["sizes"]) == len(s["prefix"]) + 1 + len(record.refs), uid
        assert s["goal"] and all(s["sizes"]), uid
        context = (fid, s["program"], s["recipe"], s["prefix"])
        assert starts.setdefault(record.root, context) == context, uid
        if record.release in SEGMENTS:
            published += 1
            count += len(record.refs)
        for table, fields in s["goal"]:
            assert all(0 <= int(i) < len(tables[table][2]) for i in fields), uid
        if record.release == "DS1-grid":
            for i, addr in enumerate(record.refs):
                grid[record.root, record.refs[:i]].add(addr)
    widths = Counter((len(prefix) + 1, len(opts)) for (_, prefix), opts in grid.items() if len(opts) > 1)
    assert widths == {(1, 2): 18, (2, 4): 36, (3, 2): 80}, widths
    assert published == 132242 and count == 711738
    assert len(data.samples) == published + sum(len(data.channels.get(name, ())) for name in UNPUBLISHED)
    print(published, "published records,", count, "resolved published port references")
    print(len(frames), "public frames across all loaded scopes")


def check_view(data, scope, example):
    """Independently count witnesses, including repeated addresses in later slots."""
    uid = example["id"]
    row = data.samples[uid]
    goal = json.loads(row.line)[1]["goal"]
    assert example["source"]["goalProjection"] == json.dumps(goal, sort_keys=True, separators=(",", ":"))
    tokens = example["groups"][0]["tokens"]
    assert tuple(t["text"] for t in tokens if t["kind"] == "ref") == row.refs
    assert [t["size"] for t in tokens[:-2]] == example["source"]["sizes"]
    assert [t["kind"] for t in tokens[-2:]] == ["control", "goal"]
    assert all(not r["goal"] for r in example["frames"][0]["rows"])
    assert all(r["goal"] for r in example["frames"][1]["rows"])
    for token in tokens:
        if "options" not in token:
            continue
        i = token["slot"] - 1
        witnesses = Counter(
            refs[i]
            for peer, refs in data.roots[row.root]
            if data.samples[peer].release in data.members[scope]
            and len(refs) > i
            and refs[:i] == row.refs[:i]
        )
        assert witnesses == {b["ref"]: b["count"] for b in token["options"]}
        for branch in token["options"]:
            dst = data.samples[branch["id"]]
            assert dst.release in data.members[scope] and dst.root == row.root
            assert dst.refs[:i] == row.refs[:i] and dst.refs[i] == branch["ref"]
            if branch["ref"] == row.refs[i]:
                assert branch["id"] == uid


def check_hidden(data, scope, uid):
    try:
        data.sample(scope, "all", uid)
    except ValueError:
        return
    raise AssertionError(f"{uid} unexpectedly visible in {scope}")


def check_shapes(data, scope, pools):
    """Derive exact third-slot witnesses independently from every scoped row."""
    first, branching = {}, set()
    members = [uid for name in data.members[scope] for uid in data.channels[name]]
    assert set(members) == set(pools["all"]) and len(members) == len(pools["all"])
    for uid in members:
        row = data.samples[uid]
        if len(row.refs) >= 3:
            prefix = (row.root, row.refs[:2])
            if first.setdefault(prefix, row.refs[2]) != row.refs[2]:
                branching.add(prefix)
    three, fork3 = set(pools["three"]), set(pools["fork3"])
    assert len(three) == len(pools["three"]) and len(fork3) == len(pools["fork3"])
    assert fork3 <= three and fork3 <= set(pools["late"])
    for uid in members:
        row = data.samples[uid]
        assert (uid in three) == (len(row.refs) >= 3), (scope, uid)
        assert (uid in fork3) == (len(row.refs) >= 3 and (row.root, row.refs[:2]) in branching), (scope, uid)
    combined = scope.endswith("+")
    meta = data.meta[scope.rstrip("+")]
    assert meta["combined" if combined else "own"] == {k: len(pools[k]) for k in MODES}
    assert meta["shapeCombined" if combined else "shapeOwn"] == {k: len(pools[k]) for k in SHAPES}
    if scope in EXPECTED_SHAPES:
        assert (len(three), len(fork3)) == EXPECTED_SHAPES[scope]


def check_scopes(data):
    expected = dict(EXPECTED)
    for name in UNPUBLISHED.keys() & data.channels.keys():
        counts = issuance_counts(name)
        expected[name] = tuple(counts[k] for k in MODES)
    assert data.scopes.keys() == expected.keys()
    for scope, pools in data.scopes.items():
        counts = {k: len(v) for k, v in pools.items()}
        print(scope, counts)
        assert counts.keys() == set(MODES + SHAPES) and tuple(counts[k] for k in MODES) == expected[scope]
        assert set(pools["late"]) <= set(pools["fork"]) <= set(pools["all"])
        check_shapes(data, scope, pools)
        for mode, choices in pools.items():
            if not choices:
                try:
                    data.sample(scope, mode, "")
                except ValueError as error:
                    assert str(error) == "empty selection", (scope, mode, error)
                    continue
                raise AssertionError(f"{scope} returned a sample for empty mode {mode}")
            example = data.sample(scope, mode, "", exclude=choices[0])
            assert example["id"] in choices and (len(choices) == 1 or example["id"] != choices[0])
            check_view(data, scope, example)
            if mode == "three":
                assert len(example["source"]["refs"]) >= 3
            elif mode == "fork3":
                assert any(
                    t.get("slot") == 3 and len(t["options"]) > 1 for t in example["groups"][0]["tokens"]
                )
            elif mode != "all":
                assert any(
                    len(t.get("options", [])) > 1 and t["slot"] >= (2 if mode == "late" else 1)
                    for t in example["groups"][0]["tokens"]
                )
    grid = data.channels["DS1-grid"]
    for uid in grid:
        check_view(data, "DS1-grid", data.sample("DS1-grid", "all", uid))
    assert data.sample("DS1-grid+", "all", grid[0])["id"] == grid[0]
    for scope in ("DS1", "DS2-P+", "DS2-H+"):
        check_hidden(data, scope, grid[0])


def check_issuance(data):
    """Keep independent training views out of every published and inherited scope."""
    for name in inventory.INVENTORIES.keys() & data.channels.keys():
        check_inventory(data, name)
    for name in SEGMENTS:
        assert "issuance" not in data.meta[name]
        assert data.meta[name]["release"] == SEGMENTS[name].release
        assert data.meta[name]["pool"] == SEGMENTS[name].pool
    for name in ISSUANCES:
        if name in data.channels:
            check_issued_views(data, name)


def check_inventory(data, name):
    manifest, positions = inventory.INVENTORIES[name]
    meta = data.meta[name]
    assert meta["inventory"] == {k: manifest[k] for k in ("index", "order", "studies", "counts")}
    assert meta["pool"] is None and meta["release"] is None
    assert not {"combined", "shapeCombined", "issuance"}.intersection(meta)
    assert data.members[name] == {name}
    assert meta["own"] == manifest["draws"] and meta["shapeOwn"] == manifest["shape"]
    assert meta["sha256"] == manifest["sha256"]
    for scope, members in data.members.items():
        if scope != name:
            assert name not in members
            check_hidden(data, scope, data.channels[name][0])
            check_hidden(data, name, data.scopes[scope]["all"][0])
    arity, rules = Counter(), set()
    for uid, (batch, idx) in zip(data.channels[name], positions, strict=True):
        assert uid.startswith(name + ".") and data.samples[uid].release == name
        example = data.sample(name, "all", uid)
        check_view(data, name, example)
        source = example["source"]
        inventory.require_row(source, batch, idx, manifest)
        assert example["origin"] == {k: batch[k] for k in ("summary", "request")}
        arity[str(len(source["refs"]))] += 1
        rules.add(source["rule"])
    assert arity == manifest["arity"] and len(rules) == manifest["rules"]
    assert sum(int(k) * n for k, n in arity.items()) == manifest["refs"]


def check_issued_views(data, name):
    meta = data.meta[name]
    issue = ISSUANCES[name]
    assert meta["issuance"] == issue
    assert meta["pool"] is None and meta["release"] is None and "combined" not in meta
    assert "shapeCombined" not in meta
    assert meta["count"] == issue["issued"] and meta["own"] == issuance_counts(name)
    assert data.members[name] == {name}
    ids = set(data.channels[name])
    assert len(ids) == issue["issued"] and set(data.scopes[name]["all"]) == ids
    for scope in data.scopes.keys() - {name}:
        assert name not in data.members[scope] and ids.isdisjoint(data.scopes[scope]["all"])
        check_hidden(data, name, data.scopes[scope]["all"][0])
        for uid in ids:
            check_hidden(data, scope, uid)

    arities, rules = Counter(), set()
    second = defaultdict(set)
    positions = 0
    for index, uid in enumerate(data.channels[name]):
        assert data.samples[uid].release == name and uid.startswith(name + "."), uid
        view = data.sample(name, "all", uid)
        check_view(data, name, view)
        forks = [t["slot"] for t in view["groups"][0]["tokens"] if len(t.get("options", [])) > 1]
        assert (uid in data.scopes[name]["fork"]) == bool(forks), uid
        assert (uid in data.scopes[name]["late"]) == any(slot >= 2 for slot in forks), uid
        assert (uid in data.scopes[name]["fork3"]) == (3 in forks), uid
        source = view["source"]
        assert view["dataset"] == name and source["index"] == index
        for field in ("bank", "order", "program", "evidence", "revision"):
            assert source[field] == meta["issuance"][field], (uid, field)
        arities[len(source["refs"])] += 1
        rules.add(source["rule"])
        positions += source["ordinal"] + 1
        if len(source["refs"]) == 2:
            first, last = source["refs"]
            second[data.samples[uid].root, first].add(last)
    refs = sum(len(data.samples[uid].refs) for uid in ids)
    if name == FRESH:
        assert issue["issued"] == 18 and meta["own"] == FRESH_COUNTS
        assert arities == {1: 10, 2: 8} and len(rules) == 6 and positions == 196
        assert Counter(map(len, second.values())) == {1: 6, 2: 1}
        assert refs == 26
    else:
        assert {str(k): v for k, v in arities.items()} == issue["arity"], name
        assert positions == issue["positions"] and refs == issue["refs"], name
    print(name, len(ids), "independent views,", refs, "resolved port references,", positions, "path positions")


def check_branch_links(data):
    if "Fresh-Distinct" in data.channels:
        a, b = [data.sample("Fresh-Distinct", "late", uid) for uid in DISTINCT_PAIR]
        assert a["frames"][0] == b["frames"][0] and a["frames"][1] != b["frames"][1]
        assert a["source"]["recipe"] == b["source"]["recipe"] == 495
        assert a["source"]["refs"] == ["(1,290,1)", "(1,328,1)"]
        assert b["source"]["refs"] == ["(1,290,1)", "(1,292,1)"]
        for view in (a, b):
            step = view["groups"][0]["tokens"][2]
            assert step["slot"] == 2 and {v["id"] for v in step["options"]} == set(DISTINCT_PAIR)
    pair = [data.sample("DS1-grid", "all", "DS1-grid.bd3bbe0d229603ce." + n) for n in ("31", "30")]
    assert pair[0]["frames"][0] == pair[1]["frames"][0]
    assert pair[0]["frames"][1] != pair[1]["frames"][1]
    assert pair[0]["source"]["refs"][:2] == pair[1]["source"]["refs"][:2]
    assert pair[0]["source"]["refs"][2] != pair[1]["source"]["refs"][2]
    # An explicit earlier branch can be valid even when its continuation no longer forks.
    late = set(data.scopes["DS1"]["late"])
    for uid in data.scopes["DS1"]["late"]:
        root = data.samples[uid].root
        if all(peer in late for peer, _ in data.roots[root]):
            continue
        view = data.sample("DS1", "late", uid)
        for token in view["groups"][0]["tokens"]:
            for branch in token.get("options", []):
                if branch["id"] not in late:
                    alternate = data.sample("DS1", "late", branch["id"])
                    assert alternate["id"] == branch["id"]
                    check_view(data, "DS1", alternate)
                    return
    raise AssertionError("no eligible late-to-early branch fixture found")


def check_tuple_witness(data, view, token):
    scope = "Fresh-Tuples"
    assert token["slot"] == 3 and len(token["options"]) == 3
    assert set(data.scopes[scope]["fork3"]) == set(data.channels[scope])
    first = view["source"]
    assert first["rule"] == 105 and first["run"] == 9
    assert first["refs"] == ["(1,76,1)", "(1,78,1)", "(1,80,1)", "(6,1,5)", "(1,2,1)"]
    for option in token["options"]:
        if option["id"] == view["id"]:
            continue
        other = data.sample(scope, "fork3", option["id"])
        assert other["frames"][0] == view["frames"][0]
        assert other["frames"][1] != view["frames"][1]
        refs = other["source"]["refs"]
        assert [i+1 for i,(a,b) in enumerate(zip(first["refs"], refs, strict=True)) if a!=b] == [3,4]
    attached = {u for u in data.panels if u.startswith(scope+".")}
    if attached:
        assert len(attached) == 6
        for uid in attached:
            sample = data.sample(scope, "fork3", uid)
            panel = sample["nativePanel"]
            assert panel["varying"] == [3,4] and panel["fixedFinal"] is False
            assert panel["outcomes"][0]["refs"] == sample["source"]["refs"]
            assert [x["accepted"] for x in panel["outcomes"]] == [True, True, False, False]
        assert view["nativePanel"]["choices"] == 382
        assert view["nativePanel"]["outcomes"][0]["ids"] == [167,168,169,370,130]


def check_siblings(data, scope, view, token):
    """Verify each endpoint's own action and proof, not just the first example."""
    assert token["slot"] == 1 and len(token["options"]) == 2
    assert view["source"]["rule"] == 90
    linked = {uid for uid in data.panels if uid.startswith(scope + ".")}
    assert not linked or linked == set(data.channels[scope][:4])
    for i in range(4):
        uid = data.channels[scope][i]
        a = data.sample(scope, "all", uid)
        b = data.sample(scope, "all", data.channels[scope][i ^ 1])
        start = a["groups"][0]["tokens"][1]
        assert {x["id"] for x in start["options"]} == {uid, b["id"]}
        assert a["frames"][0] == b["frames"][0]
        assert (a["source"]["goalProjection"] == b["source"]["goalProjection"]) == (i >= 2)
        assert a["source"]["rule"] == (90 if i >= 2 else 91)
        assert a["source"]["refs"][1] != b["source"]["refs"][1]
        if linked:
            panel = a["nativePanel"]
            assert panel["bothSigned"] is True and panel["fixedFinal"] == (i >= 2)
            assert panel["varying"] == [1, 2] and panel["choices"] == (364 if i >= 2 else 357)
            assert [x["accepted"] for x in panel["outcomes"]] == [True, True, False, False]
            assert panel["outcomes"][0]["refs"] == a["source"]["refs"]
            assert panel["outcomes"][1]["refs"] == b["source"]["refs"]


def check_contracts(data):
    """Keep the links and counts in the current website in sync with the release index."""
    docs = Path(__file__).resolve().parents[1] / "abi-contracts"
    link = re.compile(r"\[([^\[\]\n]+)\]\(/reference\?page=dataset-quality&review=off&([^)]+)\)")
    counts, pinned = set(), set()
    links, skipped = 0, Counter()
    overlap = set()
    matrix_link = False
    for page in ("overview", "project-map", "dataset-quality", "token-stream", "metrics"):
        current = json.loads((docs / (page + ".json")).read_text(encoding="utf-8"))["versions"][0]
        assert link.search(current["summary"]), page
        assert "8736/" not in json.dumps(current), page
        for label, query in link.findall(json.dumps(current, ensure_ascii=False)):
            params = dict(parse_qsl(query))
            ds = params["dataset"]
            mode = params.get("mode", "all")
            scope = ds + ("+" if params.get("inherit") == "1" else "")
            count_link = page == "dataset-quality" and re.fullmatch(r"(?:发布 |新增 )?[0-9,]+", label)
            assert mode in MODES + SHAPES, mode
            if ds in dict(inventory.SCOPES) and ds not in inventory.INVENTORIES:
                assert scope == ds
                skipped[ds] += 1
                continue
            if "id" in params:
                if scope == "Fresh-Relations":
                    uid, step, slot = "Fresh-Relations.1bb9f77558edfae9.10", "3", 2
                    matrix_link = True
                elif scope == "DS1":
                    uid, receipt = PARENT_OVERLAP[label]
                    step, slot = "2", 1
                    overlap.add((page, label))
                elif scope == "Fresh-Distinct":
                    assert params["id"] in DISTINCT_PAIR
                    uid, step, slot = params["id"], "3", 2
                elif scope in SIBLINGS:
                    uid, step, slot = SIBLINGS[scope]
                else:
                    uid, step, slot = PINNED_BRANCHES[scope]
                    pinned.add(scope)
                assert (params["id"], params["step"], params["target"]) == (uid, step, "1")
            if ds in UNPUBLISHED:
                assert scope == ds
                if ds in inventory.INVENTORIES:
                    receipt = inventory.INVENTORIES[ds].meta
                    expected = receipt["draws" if mode in MODES else "shape"][mode]
                    assert expected > 0, (scope, mode, "empty sample link")
                    if count_link:
                        assert label.split()[-1] == f"{expected:,}", (label, scope, expected)
                elif mode in MODES:
                    assert issuance_counts(ds)[mode] > 0, (scope, mode, "empty sample link")
                if ds not in data.channels:
                    skipped[ds] += 1
                    continue
            n = len(data.scopes[scope][mode])
            assert n > 0, (scope, mode, "empty sample link")
            links += 1
            if "id" in params:
                assert params["id"] in data.scopes[scope][mode], (scope, mode, params["id"])
                view = data.sample(scope, mode, params["id"])
                t = view["groups"][0]["tokens"][int(params["step"]) - 1]
                if scope == "Fresh-Relations":
                    assert t["slot"] == slot and view["source"]["rule"] == 90
                    related = {u for u in data.panels if u.startswith("Fresh-Relations.")}
                    if related:
                        assert related == {uid}
                        panel = view["nativePanel"]
                        assert panel["choices"] == 364
                        assert [x["accepted"] for x in panel["outcomes"]] == [
                            True,
                            True,
                            False,
                            False,
                        ]
                        assert panel["outcomes"][0]["refs"] == view["source"]["refs"]
                    continue
                if scope == "DS1":
                    assert view["source"]["receipt"] == receipt and view["source"]["rule"] == 575
                if scope in ("Fresh-Direct", "Fresh-Tail"):
                    assert view["source"]["rule"] == 105 and view["source"]["refs"][2] == "(1,26,1)"
                    assert view["source"]["run"] == (12 if scope == "Fresh-Tail" else 9)
                    if any(k.startswith(scope+".") for k in data.panels):
                        panel = view["nativePanel"]
                        assert panel["varying"] == [3, 4] and panel["fixedFinal"] is False
                        assert [cell["accepted"] for cell in panel["outcomes"]] == [True, True, False, False]
                        assert panel["outcomes"][0]["refs"] == view["source"]["refs"]
                if scope == "Fresh-Tuples":
                    check_tuple_witness(data, view, t)
                    continue
                if scope in SIBLINGS:
                    check_siblings(data, scope, view, t)
                    continue
                assert t["slot"] == slot and len(t["options"]) == 2
                branch = next(o["id"] for o in t["options"] if o["id"] != view["id"])
                sibling = data.sample(scope, mode, branch)
                assert sibling["frames"][0] == view["frames"][0]
                assert sibling["frames"][1] != view["frames"][1]
                i = slot - 1
                assert sibling["source"]["refs"][:i] == view["source"]["refs"][:i]
                assert sibling["source"]["refs"][i] != view["source"]["refs"][i]
                if ds == FRESH:
                    assert view["source"]["recipe"] == sibling["source"]["recipe"] == 495
                    assert view["source"]["refs"] == ["(1,290,1)", "(1,292,1)"]
                    assert sibling["source"]["refs"] == ["(1,290,1)", "(1,328,1)"]
            elif count_link:
                assert label.split()[-1] == f"{n:,}", (label, scope, n)
                counts.add((scope, params.get("mode", "default")))
    assert overlap == {(page, label) for page in ("dataset-quality", "metrics") for label in PARENT_OVERLAP}
    assert matrix_link and pinned == PINNED_BRANCHES.keys()
    for name in sorted((UNPUBLISHED.keys() | skipped.keys()) - data.channels.keys()):
        print(f"SKIP {skipped[name]} optional {name} sample links: {name}.jsonl.gz not available")
    for name in data.channels:
        for mode in ("default", *MODES):
            if mode != "default" and not data.scopes[name][mode]:
                continue
            assert (name, mode) in counts, (name, mode)
    print(links, "sample links,", len(counts), "documented draw counts")


def check(folder):
    if not __debug__:
        raise RuntimeError("assertions must be enabled")
    data = Samples(folder)
    assert SEGMENTS.keys() <= data.channels.keys() <= SEGMENTS.keys() | UNPUBLISHED.keys()
    check_records(data)
    check_scopes(data)
    check_issuance(data)
    check_branch_links(data)
    check_contracts(data)


if __name__ == "__main__":
    check(Path(sys.argv[1]))
