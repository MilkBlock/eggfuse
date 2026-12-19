"""Offline ABI Doc contract checks. No SQLite or training runtime is used."""

import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import parse_qsl

from replay import Samples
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
# A step is a one-based Token position, not the one-based REF slot.
PINNED_BRANCHES = {
    "DS1-grid": ("DS1-grid.bd3bbe0d229603ce.31", "8", 3),
    FRESH: ("Fresh-EggCC.adc716410aa3a760.1", "3", 2),
}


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
    assert len(data.samples) == published + len(data.channels.get(FRESH, ()))
    print(published, "published records,", count, "resolved published port references")
    print(len(frames), "public frames across all loaded scopes")


def check_view(data, scope, example):
    """Independently count witnesses, including repeated addresses in later slots."""
    uid = example["id"]
    row = data.samples[uid]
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


def check_scopes(data):
    expected = dict(EXPECTED)
    if FRESH in data.channels:
        expected[FRESH] = tuple(FRESH_COUNTS[k] for k in ("all", "fork", "late"))
    assert data.scopes.keys() == expected.keys()
    for scope, pools in data.scopes.items():
        counts = {k: len(v) for k, v in pools.items()}
        print(scope, counts)
        assert (counts["all"], counts["fork"], counts["late"]) == expected[scope]
        assert set(pools["late"]) <= set(pools["fork"]) <= set(pools["all"])
        for mode, choices in pools.items():
            example = data.sample(scope, mode, "", exclude=choices[0])
            assert example["id"] != choices[0] and example["id"] in choices
            check_view(data, scope, example)
            if mode != "all":
                assert any(
                    len(t.get("options", [])) > 1 and t["slot"] >= (2 if mode == "late" else 1)
                    for t in example["groups"][0]["tokens"]
                )
    grid = data.channels["DS1-grid"]
    for uid in grid:
        check_view(data, "DS1-grid", data.sample("DS1-grid", "all", uid))
    assert data.sample("DS1-grid+", "all", grid[0])["id"] == grid[0]
    for scope in ("DS1", "DS2-P+", "DS2-H+"):
        try:
            data.sample(scope, "all", grid[0])
        except ValueError:
            continue
        raise AssertionError(f"GRID unexpectedly visible in {scope}")


def check_issuance(data):
    """Keep independent training views out of every published and inherited scope."""
    for name in SEGMENTS:
        assert "issuance" not in data.meta[name]
        assert data.meta[name]["release"] == SEGMENTS[name].release
        assert data.meta[name]["pool"] == SEGMENTS[name].pool
    if FRESH not in data.channels:
        return
    meta = data.meta[FRESH]
    assert meta["issuance"] == ISSUANCES[FRESH]
    assert meta["pool"] is None and meta["release"] is None and "combined" not in meta
    assert meta["count"] == meta["issuance"]["issued"] == 18 and meta["own"] == FRESH_COUNTS
    assert data.members[FRESH] == {FRESH}
    ids = set(data.channels[FRESH])
    assert set(data.scopes[FRESH]["all"]) == ids
    for scope in EXPECTED:
        assert FRESH not in data.members[scope] and ids.isdisjoint(data.scopes[scope]["all"])

    arities, rules = Counter(), set()
    second = defaultdict(set)
    positions = 0
    for index, uid in enumerate(data.channels[FRESH]):
        view = data.sample(FRESH, "all", uid)
        check_view(data, FRESH, view)
        source = view["source"]
        assert view["dataset"] == FRESH and source["index"] == index
        for field in ("bank", "order", "program", "evidence", "revision"):
            assert source[field] == meta["issuance"][field], (uid, field)
        arities[len(source["refs"])] += 1
        rules.add(source["rule"])
        positions += source["ordinal"] + 1
        if len(source["refs"]) == 2:
            first, last = source["refs"]
            second[data.samples[uid].root, first].add(last)
    assert arities == {1: 10, 2: 8} and len(rules) == 6 and positions == 196
    assert Counter(map(len, second.values())) == {1: 6, 2: 1}
    assert sum(len(data.samples[uid].refs) for uid in ids) == 26
    print(FRESH, "18 independent views, 26 resolved port references, 196 path positions")


def check_branch_links(data):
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


def check_contracts(data):
    """Keep the links and counts in the current website in sync with the release index."""
    docs = Path(__file__).resolve().parents[1] / "abi-contracts"
    link = re.compile(r"\[([^\[\]\n]+)\]\(/reference\?page=dataset-quality&review=off&([^)]+)\)")
    counts, pinned = set(), set()
    links = skipped = 0
    for page in ("overview", "project-map", "dataset-quality", "token-stream", "metrics"):
        current = json.loads((docs / (page + ".json")).read_text(encoding="utf-8"))["versions"][0]
        assert link.search(current["summary"]), page
        assert "8736/" not in json.dumps(current), page
        for label, query in link.findall(json.dumps(current, ensure_ascii=False)):
            params = dict(parse_qsl(query))
            ds = params["dataset"]
            mode = params.get("mode", "all")
            scope = ds + ("+" if params.get("inherit") == "1" else "")
            if "id" in params:
                uid, step, slot = PINNED_BRANCHES[scope]
                assert (params["id"], params["step"], params["target"]) == (uid, step, "1")
                pinned.add(scope)
            if ds == FRESH and FRESH not in data.channels:
                assert scope == FRESH and mode in FRESH_COUNTS
                skipped += 1
                continue
            n = len(data.scopes[scope][mode])
            links += 1
            if "id" in params:
                view = data.sample(scope, mode, params["id"])
                t = view["groups"][0]["tokens"][int(params["step"]) - 1]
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
            elif page == "dataset-quality" and re.fullmatch(r"(?:发布 |新增 )?[0-9,]+", label):
                assert label.split()[-1] == f"{n:,}", (label, scope, n)
                counts.add((scope, params.get("mode", "default")))
    assert pinned == PINNED_BRANCHES.keys()
    if FRESH not in data.channels:
        print(f"SKIP {skipped} optional {FRESH} sample links: {FRESH}.jsonl.gz not available")
    for name in data.channels:
        for mode in ("default", "all", "fork", "late"):
            assert (name, mode) in counts, (name, mode)
    print(links, "sample links,", len(counts), "documented draw counts")


def check(folder):
    if not __debug__:
        raise RuntimeError("assertions must be enabled")
    data = Samples(folder)
    assert SEGMENTS.keys() <= data.channels.keys() <= SEGMENTS.keys() | {FRESH}
    check_records(data)
    check_scopes(data)
    check_issuance(data)
    check_branch_links(data)
    check_contracts(data)


if __name__ == "__main__":
    check(Path(sys.argv[1]))
