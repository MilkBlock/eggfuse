"""Offline ABI Doc contract checks. No SQLite or training runtime is used."""

import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import parse_qsl

from replay import Samples
from replay.releases import SEGMENTS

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


def check_records(data):
    frames = {}
    starts = {}
    grid = defaultdict(set)
    count = 0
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
        count += len(record.refs)
        for table, fields in s["goal"]:
            assert all(0 <= int(i) < len(tables[table][2]) for i in fields), uid
        if record.release == "DS1-grid":
            for i, addr in enumerate(record.refs):
                grid[record.root, record.refs[:i]].add(addr)
    widths = Counter((len(prefix) + 1, len(opts)) for (_, prefix), opts in grid.items() if len(opts) > 1)
    assert widths == {(1, 2): 18, (2, 4): 36, (3, 2): 80}, widths
    assert len(data.samples) == 132242 and count == 711738
    print(
        len(data.samples), "records,", count, "resolved port references,", len(frames), "public frames"
    )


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
    assert data.scopes.keys() == EXPECTED.keys()
    for scope, pools in data.scopes.items():
        counts = {k: len(v) for k, v in pools.items()}
        print(scope, counts)
        assert (counts["all"], counts["fork"], counts["late"]) == EXPECTED[scope]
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
    counts, links = set(), 0
    for page in ("overview", "project-map", "dataset-quality", "token-stream", "metrics"):
        current = json.loads((docs / (page + ".json")).read_text(encoding="utf-8"))["versions"][0]
        assert link.search(current["summary"]), page
        assert "8736/" not in json.dumps(current), page
        for label, query in link.findall(json.dumps(current, ensure_ascii=False)):
            params = dict(parse_qsl(query))
            ds = params["dataset"]
            mode = params.get("mode", "all")
            scope = ds + ("+" if params.get("inherit") == "1" else "")
            n = len(data.scopes[scope][mode])
            links += 1
            if "id" in params:
                view = data.sample(scope, mode, params["id"])
                t = view["groups"][0]["tokens"][int(params["step"]) - 1]
                assert t["slot"] == 3 and len(t["options"]) == 2 and params["target"] == "1"
                branch = next(o["id"] for o in t["options"] if o["id"] != view["id"])
                sibling = data.sample(scope, mode, branch)
                assert sibling["frames"][0] == view["frames"][0]
                assert sibling["frames"][1] != view["frames"][1]
                assert sibling["source"]["refs"][:2] == view["source"]["refs"][:2]
                assert sibling["source"]["refs"][2] != view["source"]["refs"][2]
            elif page == "dataset-quality" and re.fullmatch(r"(?:发布 |新增 )?[0-9,]+", label):
                assert label.split()[-1] == f"{n:,}", (label, scope, n)
                counts.add((scope, params.get("mode", "default")))
    for name in data.channels:
        for mode in ("default", "all", "fork", "late"):
            assert (name, mode) in counts, (name, mode)
    print(links, "sample links,", len(counts), "documented draw counts")


def check(folder):
    if not __debug__:
        raise RuntimeError("assertions must be enabled")
    data = Samples(folder)
    assert data.channels.keys() == SEGMENTS.keys()
    check_records(data)
    check_scopes(data)
    check_branch_links(data)
    check_contracts(data)


if __name__ == "__main__":
    check(Path(sys.argv[1]))
