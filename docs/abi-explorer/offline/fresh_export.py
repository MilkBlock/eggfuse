"""Export one explicitly pinned private issuance to the local ABI viewer.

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
import re
import sys
import zlib

if __package__:
    from .fresh_pins import PINS
else:
    # Isolated execution (-I) omits the script directory from sys.path.
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from fresh_pins import PINS
    sys.path.pop(0)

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


def pin_for(study):
    require(study in PINS, "unregistered private study")
    pin = PINS[study]
    hashes = (
        pin.issuance_sha256, pin.ledger_sha256, pin.bank, pin.evidence, pin.order, pin.program
    )
    require(
        isinstance(pin.name, str)
        and re.fullmatch(r"Fresh-[A-Za-z0-9-]+", pin.name)
        and sum(p.name == pin.name for p in PINS.values()) == 1
        and isinstance(pin.revision, str)
        and re.fullmatch(r"[0-9a-f]{40}", pin.revision)
        and all(isinstance(h, str) and re.fullmatch(r"[0-9a-f]{64}", h) for h in hashes)
        and all(type(n) is int for n in (pin.issued, pin.decisions, pin.positions, pin.refs))
        and 0 < pin.issued <= min(pin.decisions, pin.positions)
        and pin.refs >= 0
        and type(pin.inline_decisions) is bool,
        "invalid private study pin",
    )
    return pin


def inputs(folder):
    pin = pin_for(folder.name)
    require(
        folder.is_absolute() and folder.resolve(strict=True) == folder,
        "expected the pinned private study copy",
    )
    files = {"issuance.json": pin.issuance_sha256, "records-v1.sqlite": pin.ledger_sha256}
    require(
        {p.name for p in folder.iterdir()} == files.keys(),
        "expected two standalone files",
    )
    for name, expected in files.items():
        path = folder / name
        require(
            not path.is_symlink() and path.is_file() and path.stat().st_nlink == 1,
            "expected regular files without links",
        )
        data = path.read_bytes()
        require(sha256(data).hexdigest() == expected, "different copy of " + name)
        if name == "issuance.json":
            summary = json.loads(data)
    return pin, summary, folder / "records-v1.sqlite"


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


def project(row, decision, proof, part, offset, signature, pin):
    text, mask, count, family, r, loc, view = row
    index = decision["index_in_bank"]
    source = {
        k: r[k] for k in ("program", "program_sha256", "initial", "family", "split")
    }
    key = digest(source)
    world = digest([pin.program, r["initial"]])
    tape = r["tape"]
    q = tape[-1]
    group = digest([pin.program, r["initial"], tape[:-1]])
    require(
        count == 1
        and family == r["family"] == "eggcc"
        and r["split"] == "train"
        and "probe_only" not in r
        and r["program_sha256"] == pin.program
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
        == [group, digest([f"{pin.program}/{q['rule']}", q["parents"]])],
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
        bank=pin.bank,
        part=part,
        offset=offset,
        group=group,
        program=pin.program,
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
        evidence=pin.evidence,
        revision=pin.revision,
        world=world,
        source_id=key,
        mine_seed=seed,
        source_index=decision["index"],
        index=index,
        order=pin.order,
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


def verify_metadata(pin, summary, bank, evidence, program):
    """Match public identities and both copies of the complete decision log when present."""
    signature = summary["signature"]
    require(
        summary["status"] == "VERIFIED_SHARD"
        and summary["revision"] == pin.revision
        and summary["bank"] == pin.bank
        and summary["evidence"] == pin.evidence
        and summary["order"] == pin.order
        and all(
            type(record["issued"]) is int and record["issued"] == pin.issued
            for record in (summary, bank, evidence)
        )
        and all(
            summary[k] is None
            for k in ("release", "training_exposure", "independent_validation")
        )
        and all(
            summary[k] == evidence[k]
            for k in ("revision", "bank", "issued", "signature", "order")
        )
        and signature == bank["signature"]
        and signature["program"] == pin.program
        and signature["version"] == VERSION
        and signature["abi"] == "compose-e/1"
        and signature["split"] == "train"
        and signature["world"] == digest([pin.program, program["initial"]]),
        "wrong issuer, program or shard",
    )
    discovery = evidence["discovery"]
    draws = discovery["decisions"]
    require(
        type(draws) is list
        and len(draws) == pin.decisions == summary["counts"]["selected"]
        and all(type(d["index"]) is int and d["index"] >= 0 for d in draws)
        and len({d["index"] for d in draws}) == len(draws),
        "incorrect discovery draw count or indices",
    )
    if pin.inline_decisions or "decisions" in summary:
        require(encode(summary.get("decisions")) == encode(draws), "decision log drift")
    decisions = [d for d in draws if "index_in_bank" in d]
    proofs = {r["source_index"]: r for r in discovery["discovery_receipts"]}
    require(
        len(proofs) == len(discovery["discovery_receipts"])
        and len(decisions) == pin.issued
        and all(
            type(d["index_in_bank"]) is int
            and d["index_in_bank"] == i
            and d["index"] in proofs
            and d["diagnostic"] == "productive"
            and "excluded" not in d
            for i, d in enumerate(decisions)
        )
        and digest([d["key"] for d in decisions]) == pin.order,
        "issuance order drift",
    )
    return decisions, proofs


def records(db, summary, pin):
    bank = get(db, "banks", pin.bank)
    evidence = get(db, "evidence", pin.evidence)
    program = get(db, "programs", pin.program)
    decisions, proofs = verify_metadata(pin, summary, bank, evidence, program)
    tables = [
        [t["name"], t["kind"], [f["name"] for f in t["schema"]]]
        for t in program["recipe"]["tables"]
    ]
    yield ["tables", pin.program, tables]
    frames, locators = set(), []
    positions = refs = 0
    for part, n in bank["parts"]:
        rows = get(db, "parts", part)
        require(
            type(n) is int and len(rows) == n and 1 <= n <= 64 and len(locators) + n <= pin.issued,
            "incorrect shard size",
        )
        for offset, row in enumerate(rows):
            decision = decisions[len(locators)]
            fid, nodes, sample = project(
                row,
                decision,
                proofs[decision["index"]],
                part,
                offset,
                summary["signature"],
                pin,
            )
            locators.append(row[5])
            positions += sample["ordinal"] + 1
            refs += len(sample["refs"])
            if fid not in frames:
                frames.add(fid)
                yield ["frame", fid, nodes]
            yield ["sample", sample]
    require(
        len(locators) == pin.issued and digest(locators) == bank["order"],
        "bank location order drift",
    )
    require((positions, refs) == (pin.positions, pin.refs), "paid positions or REF count drift")


def export(folder):
    pin, summary, path = inputs(folder)
    import sqlite3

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
            for record in records(db, summary, pin):
                out.write(encode(record) + b"\n")
    sys.stdout.buffer.write(buf.getvalue())
    print(
        pin.name,
        pin.issued,
        "issued training views",
        "order",
        summary["order"],
        file=sys.stderr,
    )


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Expected the absolute path of the pinned private study copy")
    export(Path(sys.argv[1]))
