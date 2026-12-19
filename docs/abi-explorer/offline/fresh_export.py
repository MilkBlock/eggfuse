"""Export the pinned private Fresh-EggCC issuance to the local ABI viewer.

Run with python3 -IB fresh_export.py /absolute/path/unified-fresh-f9KaMRlSnIwx.
Use a dedicated folder containing just the two copied files. No SDK, Native,
legacy snapshot or path from a training row is opened. stdout is gzip JSONL.
"""

from contextlib import closing
import gzip
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sqlite3
import sys
import zlib


NAME = "Fresh-EggCC"
STUDY = "unified-fresh-f9KaMRlSnIwx"
REVISION = "fdea387f63039a0df906207687b8d80415b58fa5"
FILES = {
    "issuance.json": "130839739e435c46f043975c5a73308dad8f1c13a4190d4e0ab47adbeb5c5b99",
    "records-v1.sqlite": "83226154d4770880292afcde0bd706c5d61342b25579ec58e24b1c9da63de883",
}
BANK = "a5db9d64eddd9983728255069a5b1b18f91015d5a426f28889a767bcb0a74709"
EVIDENCE = "54f77830e4d37f6c551b8175f64857b1f23631fecc80cc946fe4f080857a11d1"
PROGRAM = "d1423790c896fd40f6df577f4d79710721fde6954afba60989512a3a58bf38b6"
ISSUED = 18
VERSION = "ds-fresh/1"


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def encode(value):
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode()


def digest(value):
    return sha256(encode(value)).hexdigest()


def inputs(folder):
    require(
        folder.is_absolute()
        and folder.name == STUDY
        and folder.resolve(strict=True) == folder,
        "expected the pinned private study copy",
    )
    require(
        {p.name for p in folder.iterdir()} == FILES.keys(),
        "expected two standalone files",
    )
    for name, pin in FILES.items():
        path = folder / name
        require(
            not path.is_symlink() and path.is_file() and path.stat().st_nlink == 1,
            "expected regular files without links",
        )
        require(
            sha256(path.read_bytes()).hexdigest() == pin, "different copy of " + name
        )
    return json.loads(
        (folder / "issuance.json").read_bytes()
    ), folder / "records-v1.sqlite"


def get(db, kind, pin):
    # records._put packs the physical payload separately from any shard-level codec.
    key = f"datasets/fresh-v1/{kind}/{pin}"
    row = db.execute(
        "SELECT sha, size, compressed, parts, payload FROM records WHERE key=?", (key,)
    ).fetchone()
    require(row is not None, "missing private object")
    stored, size, codec, parts, payload = row
    require(not json.loads(parts) and codec in (0, 1), "expected inline records only")
    body = zlib.decompress(payload) if codec else payload
    require(
        len(body) == size and sha256(body).hexdigest() == stored == pin,
        "object digest mismatch",
    )
    return json.loads(zlib.decompress(body) if kind in ("evidence", "parts") else body)


def ref(address):
    return "(" + ",".join(map(str, address)) + ")"


def projected(words):
    # The primitive view keeps equality aliases. Scalar payloads and private
    # identities are absent. A local prefix may precede an output bundle.
    fields = None
    for i, (tag, value) in enumerate(words):
        if tag == 11:
            require(fields is None, "overlapping output rows")
            table, fields = value, {}
        elif fields is not None and tag == 3:
            kind, alias = words[i + 1]
            require(kind in (13, 14), "unknown output slot")
            if kind == 13:
                fields[value] = alias
        elif fields is not None and tag == 10:
            yield [table, fields]
            fields = None
    require(fields is None, "unterminated output row")


def frame(plan):
    # Like offline/export.py, use only the live journal, never the annotated
    # duplicate input records appended for the model's current readout.
    lines = [
        plan[0][i - 3] for i in plan[2][-1][1] if plan[0][i - 3].startswith('["port",')
    ]
    nodes = {}
    for line in lines:
        _, addr, meta, bundle = json.loads(line)
        uid = ref([*addr, meta["version"]])
        require(uid not in nodes, "duplicate live port")
        fields = {}
        if bundle:
            ((table, fields),) = projected(bundle[1])
            require(
                table == meta["table"] and bundle[0] == meta["version"],
                "public port drift",
            )
        nodes[uid] = [uid, meta["table"], fields]
    return sha256("\n".join(lines).encode()).hexdigest(), nodes


def selected(plan):
    for i, (_, domain, pick, *_) in enumerate(plan[4]):
        require(
            0 <= pick < len(domain) and 3 <= domain[pick] < len(plan[0]) + 3,
            "invalid menu index",
        )
        entry = json.loads(plan[0][domain[pick] - 3])
        if i == 0:
            require(
                len(entry) == 5 and type(entry[3]) is int, "expected a primitive recipe"
            )
            yield ["recipe", entry[3]]
        else:
            require(entry[0] == "port", "expected a public port")
            yield ["port", [*entry[1], entry[2]["version"]]]


def project(row, decision, proof, part, offset, signature, order):
    text, mask, count, family, r, loc, view = row
    index = decision["index_in_bank"]
    source = {
        k: r[k] for k in ("program", "program_sha256", "initial", "family", "split")
    }
    key = digest(source)
    world = digest([PROGRAM, r["initial"]])
    tape = r["tape"]
    q = tape[-1]
    group = digest([PROGRAM, r["initial"], tape[:-1]])
    require(
        count == 1
        and family == r["family"] == "eggcc"
        and r["split"] == "train"
        and "probe_only" not in r
        and r["program_sha256"] == PROGRAM
        and not r["higher"]
        and key == signature["source"] == r["source_id"]
        and world == signature["world"]
        and loc == [VERSION, index, len(tape) - 1, r["receipt"]],
        "incorrect training role or source",
    )
    tag, issued, source_id, seed, trace = r["origin"]
    require(
        [tag, issued, source_id, seed] == [VERSION, index, key, decision["mine_seed"]]
        and trace["locator"] == proof["origin"] == [VERSION, key, decision["index"]]
        and trace["start"] == world
        and trace["identity"] == decision["path"] == digest([world, tape])
        and decision["diagnostic"] == "productive"
        and trace["proof"] == digest(proof)
        and trace["publication"] == proof["publication"] == decision["publication"]
        and all(
            proof[k] == r[k]
            for k in ("receipt", "tape", "choices", "credit", "reward", "final_digest")
        ),
        "signed row does not match its discovery and replay evidence",
    )
    require(
        view["group"] == group
        and not view.get("policy")
        and "graph" not in q
        and decision["key"]
        == [group, digest([f"{PROGRAM}/{q['rule']}", q["parents"]])],
        "wrong public prefix or invocation",
    )
    ((plan, codes),) = json.loads(text)
    refs = [
        [p["address"]["token"], p["address"]["op"], p["version"]] for p in q["parents"]
    ]
    label = [["recipe", q["rule"]]] + [["port", a] for a in refs]
    start = len(r["choices"]) - 2 - len(label)
    require(
        start >= 0
        and mask == [0] * start + [1] * len(label) + [0, 0]
        and r["choices"][start:] == label + [["submit", 0], ["end", 0]]
        and trace["label"] == digest(label)
        and list(selected(plan)) == label
        and len(codes) == len(label),
        "ordered Binding label drift",
    )
    fid, nodes = frame(plan)
    addresses = list(map(ref, refs))
    require(set(addresses) <= nodes.keys(), "missing versioned parent")
    cut = len(view["src"])
    goal = list(projected(view["next"][cut:]))
    require(
        view["next"][:cut] == view["src"] and goal, "missing published goal projection"
    )
    sample = dict(
        bank=BANK,
        part=part,
        offset=offset,
        group=group,
        program=PROGRAM,
        frame=fid,
        receipt=r["receipt"],
        run=q["run"],
        ordinal=loc[2],
        family=family,
        recipe=q["rule"],
        kind="Primitive",
        rule=q["rule"],
        refs=addresses,
        prefix=[],
        sizes=[len(s[1]) for s in plan[4]],
        goal=goal,
        overlay=None,
        evidence=EVIDENCE,
        revision=REVISION,
        world=world,
        source_id=key,
        mine_seed=seed,
        source_index=decision["index"],
        index=index,
        order=order,
        **{
            k: trace[k]
            for k in (
                "publication",
                "proof",
                "prefix_receipt",
                "public_digest",
                "label",
            )
        },
    )
    return fid, list(nodes.values()), sample


def records(db, summary):
    bank = get(db, "banks", BANK)
    evidence = get(db, "evidence", EVIDENCE)
    program = get(db, "programs", PROGRAM)
    signature = summary["signature"]
    require(
        summary["status"] == "VERIFIED_SHARD"
        and summary["revision"] == REVISION
        and summary["bank"] == BANK
        and summary["evidence"] == EVIDENCE
        and summary["issued"] == bank["issued"] == ISSUED
        and all(
            summary[k] is None
            for k in ("release", "training_exposure", "independent_validation")
        )
        and all(
            summary[k] == evidence[k]
            for k in ("revision", "bank", "issued", "signature", "order")
        )
        and signature == bank["signature"]
        and signature["program"] == PROGRAM
        and signature["version"] == VERSION
        and signature["abi"] == "compose-e/1"
        and signature["split"] == "train"
        and signature["world"] == digest([PROGRAM, program["initial"]]),
        "wrong issuer, program or shard",
    )
    discovery = evidence["discovery"]
    decisions = [d for d in discovery["decisions"] if "index_in_bank" in d]
    proofs = {r["source_index"]: r for r in discovery["discovery_receipts"]}
    require(
        len(proofs) == len(discovery["discovery_receipts"])
        and [d["index_in_bank"] for d in decisions] == list(range(ISSUED))
        and digest([d["key"] for d in decisions]) == summary["order"],
        "issuance order drift",
    )
    tables = [
        [t["name"], t["kind"], [f["name"] for f in t["schema"]]]
        for t in program["recipe"]["tables"]
    ]
    yield ["tables", PROGRAM, tables]
    frames, locators = set(), []
    for part, n in bank["parts"]:
        rows = get(db, "parts", part)
        require(len(rows) == n and 1 <= n <= 64, "incorrect shard size")
        for offset, row in enumerate(rows):
            decision = decisions[len(locators)]
            fid, nodes, sample = project(
                row,
                decision,
                proofs[decision["index"]],
                part,
                offset,
                signature,
                summary["order"],
            )
            locators.append(row[5])
            if fid not in frames:
                frames.add(fid)
                yield ["frame", fid, nodes]
            yield ["sample", sample]
    require(
        len(locators) == ISSUED and digest(locators) == bank["order"],
        "bank location order drift",
    )


def export(folder):
    summary, path = inputs(folder)
    # Buffer this small shard until all rows and both orders are verified.
    buf = BytesIO()
    with closing(
        sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)
    ) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("PRAGMA temp_store=MEMORY")
        require(
            db.execute("PRAGMA query_only").fetchone() == (1,),
            "read-only mode unavailable",
        )
        with gzip.GzipFile(fileobj=buf, mode="wb", compresslevel=1, mtime=0) as out:
            for record in records(db, summary):
                out.write(encode(record) + b"\n")
    sys.stdout.buffer.write(buf.getvalue())
    print(
        NAME,
        ISSUED,
        "issued training views",
        "order",
        summary["order"],
        file=sys.stderr,
    )


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Expected the absolute path of the pinned private study copy")
    export(Path(sys.argv[1]))
