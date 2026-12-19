"""Run from the pinned EggFuse source checkout. stdout is gzip JSONL.
Only the isolated immutable copy and static, digest-checked programs are read.
No imports from the training package and no Native execution.
"""

import gzip
import hashlib
import json
import sqlite3
import sys
import zlib
from pathlib import Path


def export(name):
    """Run explicitly with one of the four pinned segment names."""
    if name not in {"DS1", "DS1-grid", "DS2-P", "DS2-H"}:
        raise ValueError("unknown dataset")
    root = Path.cwd()
    snapshot = root.parent / "runtime/rwkv-ablate.Tqkt8mKg/input.sqlite"
    if not __debug__ or snapshot.is_symlink() or snapshot.stat().st_nlink != 1:
        raise RuntimeError("need an isolated snapshot and active assertions")
    assert snapshot.resolve() == snapshot and snapshot.stat().st_size == 1659731968
    db = sqlite3.connect(snapshot.as_uri() + "?mode=ro&immutable=1", uri=True)
    db.execute("pragma query_only=ON")

    def get(kind, key):
        c, p, b = db.execute(
            "select compressed,parts,payload from records where key=?",
            ("datasets/ds1/" + kind + "/" + key,),
        ).fetchone()
        assert not json.loads(p)
        b = zlib.decompress(b) if c else b
        assert hashlib.sha256(b).hexdigest() == key
        return b

    def roster(name):
        return json.loads((root / "python/eggfuse/playgrounds" / (name + ".json")).read_bytes())

    pins = roster("ds1")
    grid = "bfdc932fbf801f759528e8be5d9c24f58f07ab2a50bfcf2559f8760fbad16322"
    ds2p = roster("ds2_primitive")
    ds2h = roster("ds2_higher")

    def meta(k):
        return json.loads(get("banks", k))

    def entries(k):
        for pin, n, size in meta(k)["parts"]:
            b = get("parts", pin)
            rr = json.loads(zlib.decompress(b))
            assert len(rr) == n and len(b) == size
            for i, x in enumerate(rr):
                yield pin, i, x

    def sha(b):
        return hashlib.sha256(b).hexdigest()

    def js(x):
        return json.dumps(x, sort_keys=True, separators=(",", ":")).encode()

    def digest(x):
        return sha(js(x))

    assert digest(pins) == "79600b67227a12f308d04c68bcac664331efed7deeda09016fab8e3830669a9a"
    assert digest(ds2p) == "741453803e517551c240e573093d67d859f5e30f7025cfe650b0efa40cacb04a"
    assert digest(ds2h) == "30ecb03c04176d1f0cf8eeeb0cb3177e5f53e98d76103e5bd5c0abca01e11f75"
    teachers = root / "python/eggfuse/training/teachers"
    sign = {
        "version": "ds-bank/1",
        "role": "train",
        "abi": "compose-e/1",
        "native": sha((root.parent / "runtime/bin/_native.abi3.so").read_bytes()),
        "alignment": sha((teachers / "ds_admission.py").read_bytes()),
    }
    overlay_code = sha((teachers / "ds_higher_view.py").read_bytes())
    sources = {
        "DS1": [(k, None) for k in sorted(pins)],
        "DS1-grid": [(grid, 224)],
        "DS2-P": ds2p,
        "DS2-H": ds2h,
    }

    def tables(r):
        p = r["program_sha256"]
        if p in programs:
            return
        filename = Path(r["program"])
        for old, new in [
            ("/Volumes/Extreme SSD/eggfuse-experiments", root.parent / "artifacts"),
            ("/Volumes/EggFuseWorkspace/EggFuse", root),
            ("/Volumes/EggFuseWorkspace", root.parent),
        ]:
            if filename.is_relative_to(old):
                filename = new / filename.relative_to(old)
                break
        if str(filename).endswith("/math_mini/sample/data/program.json"):
            filename = root / "cem/math_mini/sample/data/program.json"
        assert filename.resolve() == filename and filename.is_relative_to(root.parent)
        assert filename.suffix == ".json"
        buf = filename.read_bytes()
        assert sha(buf) == p
        info = json.loads(buf)["recipe"]["tables"]
        emit(["tables", p, [[t["name"], t["kind"], [f["name"] for f in t["schema"]]] for t in info]])
        programs.add(p)

    def ref(t):
        return "(" + ",".join(map(str, t)) + ")"

    def projected(words):
        # OUTPUT_TABLE starts a published row, SLOT+OUTPUT_SHARED carries equality.
        fields = None
        for i, (tag, val) in enumerate(words):
            if tag == 11:
                fields = {}
                table = val
            elif fields is not None and tag == 3:
                k, u = words[i + 1]
                assert k in (13, 14)
                if k == 13:
                    fields[val] = u
            elif fields is not None and tag == 10:
                yield [table, fields]
                fields = None
        assert fields is None

    def graph(plan, higher):
        # Only the live record ids, not the duplicate readout records with use annotations.
        data = [plan[0][i - 3] for i in plan[2][-1][1] if plan[0][i - 3].startswith('["port",')]
        fid = sha(("\n".join(data)).encode())
        if fid not in frames:
            nodes = []
            for line in data:
                _, addr, meta, bundle = json.loads(line)
                uid = ref([*addr, meta["version"]])
                fields = {}
                if bundle:
                    assert bundle[0] == meta["version"]
                    words = bundle[1]
                    if higher:
                        for j in range(0, len(words), 2):
                            (slot, i), (k, u) = words[j : j + 2]
                            assert slot == 3 and k == 13
                            fields[i] = u
                    else:
                        ((table, fields),) = projected(words)
                        assert table == meta["table"]
                nodes.append([uid, meta["table"], fields])
            assert len({z[0] for z in nodes}) == len(nodes)
            emit(["frame", fid, nodes])
            frames.add(fid)
        return fid

    def extract(k, n):
        doc = meta(k)
        assert doc["signature"] == sign
        count = sum(a[1] for a in doc["parts"])
        assert n is None or count == n
        overlay = pins.get(k)
        if overlay:
            pin, code, patches = json.loads(zlib.decompress(get("overlays", overlay)))
            assert k == pin and code == overlay_code and count == len(patches)
        for j, (part, offset, row) in enumerate(entries(k)):
            text, mask, c, f, r, loc, v = row
            assert r["split"] == "train" and "probe_only" not in r and c == 1
            assert loc[3] == r["receipt"] and len(mask) == len(r["choices"])
            tables(r)
            ((plan, _),) = json.loads(text)
            q = r["tape"][loc[2]]
            is_h = "graph" in q
            if overlay:
                receipt, changes, _, goal, _ = patches[j]
                assert v["policy"] and receipt == r["receipt"] and goal
                for pos, replacement in changes:
                    plan[0][pos] = replacement
            else:
                assert not v.get("policy") and v["next"][: len(v["src"])] == v["src"]
                goal = v["next"][len(v["src"]) :]
            a = [t for t, w in zip(r["choices"], mask) if w]
            assert len(plan[4]) == len(a)
            rid = next(t for t, (kind, _) in enumerate(a) if kind == "recipe")
            recipe = a[rid][1]
            parents = q["graph"]["boundary"] if is_h else q["parents"]
            refs = [[b["address"]["token"], b["address"]["op"], b["version"]] for b in parents]
            assert a[rid + 1 :] == [["port", z] for z in refs]
            if is_h:
                h = r["higher"][q["graph"]["layout"]]
                rule = digest([r["template"], h["layout"]])
                kind = "Recursive" if h["nested"] else "Higher"
            else:
                rule = recipe
                kind = "Primitive"
            assert v["group"] == digest([r["program_sha256"], r["initial"], r["tape"][: loc[2]]])
            fid = graph(plan, is_h)
            assert goal and goal[0][0] == 11
            emit(
                [
                    "sample",
                    {
                        "bank": k,
                        "part": part,
                        "offset": offset,
                        "group": v["group"],
                        "program": r["program_sha256"],
                        "frame": fid,
                        "receipt": r["receipt"],
                        "run": q["run"],
                        "ordinal": loc[2],
                        "family": r.get("source_family") or f,
                        "recipe": recipe,
                        "kind": kind,
                        "rule": rule,
                        "refs": list(map(ref, refs)),
                        "prefix": a[:rid],
                        "sizes": [len(sel[1]) for sel in plan[4]],
                        "goal": list(projected(goal)),
                        "overlay": overlay,
                    },
                ]
            )
        assert count == j + 1
        return count

    def emit(record):
        out.write(js(record) + b"\n")

    frames = set()
    programs = set()
    with gzip.GzipFile(fileobj=sys.stdout.buffer, mode="wb", compresslevel=1, mtime=0) as out:
        for key, n in sources[name]:
            num = extract(key, n)
            print(name, key[:7], num, "rows, total frames", len(frames), file=sys.stderr, flush=True)
    db.close()


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Expected a single release ID")
    export(sys.argv[1])
