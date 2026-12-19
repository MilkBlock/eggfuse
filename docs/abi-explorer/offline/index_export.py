"""Join pinned private fresh projections in fresh-summary-index/1 keep order.

python3 -IB offline/index_export.py /ABS/kept.json INDEX_SHA256 /ABS/GZIP_DIR \
    /ABS/SUMMARY_DIR GZIP_MANIFEST_SHA256 > new.jsonl.gz

Only read explicit files. The manifest pins the original *compressed* bytes
from fresh_export.py. The projections alone cannot reconstruct a Native proof.
"""

from collections import Counter
import gzip
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
import sys
import zlib

if __package__:
    from . import fresh_export as fresh
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import fresh_export as fresh
    sys.path.pop(0)

digest, encode, require = fresh.digest, fresh.encode, fresh.require
TARGET = 10_000_000
SCOPE = ("version", "abi", "split", "input_sha256", "program", "world", "native")
# ds_fresh_bank._bytes preserves the insertion order of fresh._signature.
SIGNATURE = ("world", "input_sha256", "version", "abi", "native", "sdk", "source", "split", "program")


def _sha(value):
    return type(value) is str and re.fullmatch("[0-9a-f]{64}", value)


def _uint(value):
    return type(value) is int and value >= 0


def _fields(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "duplicate JSON field")
    return obj


def _read(path):
    require(
        path.is_absolute() and path.resolve(strict=True) == path
        and path.is_file() and path.stat().st_nlink == 1,
        "expected an absolute regular file without links",
    )
    return path.read_bytes()


def _pinned(path, expected):
    require(_sha(expected), "invalid SHA-256")
    data = _read(path)
    require(sha256(data).hexdigest() == expected, "SHA-256 mismatch")
    return data


def _private(doc):
    return (
        doc.get("published", False) is False and doc.get("training_authority", False) is False
        and all(doc[k] is None for k in ("release", "training_exposure", "independent_validation"))
    )


def _decisions(summary, batch, scope):
    sig, funnel = summary["signature"], summary["funnel"]
    n, draws, request = summary["issued"], summary["decisions"], summary["request"]
    require(
        _private(summary) and _uint(n)
        and summary["status"] == ("VERIFIED_SHARD" if n else "NO_ELIGIBLE_CELL")
        and (_sha(summary["bank"]) if n else summary["bank"] is None)
        and _sha(summary["evidence"]) and re.fullmatch("[0-9a-f]{40}", summary["revision"])
        and all(encode(batch[k]) == encode(summary[k]) for k in ("bank", "evidence", "revision", "issued", "order"))
        and batch["sdk"] == sig["sdk"] and batch["source"] == sig["source"]
        and sig["version"] == fresh.VERSION and sig["abi"] == "compose-e/1" and sig["split"] == "train"
        and all(_sha(sig[k]) for k in ("world", "input_sha256", "program", "native", "source", "sdk"))
        and {k: sig[k] for k in SCOPE} == scope
        and funnel["version"] == "ds_issue_v1" and funnel["target"] == TARGET
        and funnel["training_exposure"] is None and funnel["independent_validation"] is None
        and type(draws) is list and len(draws) == summary["counts"].get("selected", 0) == funnel["selected"]
        and funnel["issued"] == funnel["issued_ancestries"] == n,
        "summary metadata drift",
    )
    signed, cells, ancestors, indices, paths = [], set(), set(), set(), set()
    diagnostics, excluded = Counter(), Counter()
    for d in draws:
        i, path, seed = d["index"], d["path"], d["mine_seed"]
        status = d["diagnostic"]
        require(
            _uint(i) and i < funnel["candidates"] and i not in indices
            and _sha(path) and path not in paths and _sha(d["publication"])
            and _uint(seed) and request["seed"] <= seed < request["seed"] + request["rounds"]
            and type(status) is str and status.strip(),
            "invalid draw",
        )
        indices.add(i)
        paths.add(path)
        diagnostics[status] += 1
        if status != "productive" or "excluded" in d:
            require(not {"index_in_bank", "key", "ancestry"}.intersection(d), "unsigned draw has a Cell")
            if "excluded" in d:
                require(status == "productive" and d["excluded"].strip(), "invalid exclusion")
                excluded[d["excluded"]] += 1
            continue
        key, ancestry = d["key"], d["ancestry"]
        require(
            _uint(d["index_in_bank"]) and d["index_in_bank"] == len(signed)
            and type(key) is list and len(key) == 2 and all(map(_sha, key))
            and tuple(key) not in cells and _sha(ancestry) and ancestry not in ancestors,
            "invalid signed identity",
        )
        cells.add(tuple(key))
        ancestors.add(ancestry)
        signed.append(d)
    require(
        dict(diagnostics) == funnel["diagnostics"] and dict(excluded) == funnel["exclusions"]
        and len(signed) == n and digest([d["key"] for d in signed]) == batch["order"],
        "decision count or order drift",
    )
    return signed


def _batches(index, folder):
    require(
        index["version"] == "fresh-summary-index/1" and index["status"] == "CHECKED"
        and index["single_world"] is True and _private(index) and index["published"] is False
        and index["training_authority"] is False and index["target"] == TARGET and index["batches"],
        "invalid index",
    )
    studies, sdks, cells, ancestors, first = set(), set(), {}, set(), []
    issued = 0
    for batch in index["batches"]:
        study = batch["study"]
        require(re.fullmatch("unified-fresh-[A-Za-z0-9]{12}", study) and study not in studies, "invalid study")
        studies.add(study)
        raw = _pinned(folder / (study + ".json"), batch["sha256"])
        summary = json.loads(raw, object_pairs_hook=_fields)
        signed = _decisions(summary, batch, index["scope"])
        sdks.add(batch["sdk"])
        issued += len(signed)
        keep, exact, related = [], 0, 0
        for i, d in enumerate(signed):
            cell, ancestry = tuple(d["key"]), d["ancestry"]
            if cell in cells:
                require(cells[cell] == ancestry, "conflicting ancestry")
                exact += 1
                continue
            # Even a duplicate ancestry makes this Cell seen in later batches.
            cells[cell] = ancestry
            if ancestry in ancestors:
                related += 1
                continue
            ancestors.add(ancestry)
            keep.append(i)
            first.append((cell, ancestry))
        overlap = dict(added=len(keep), repeat_cell=exact, repeat_ancestry_only=related, repeated=exact + related)
        require(
            encode(keep) == encode(batch["keep"]) and encode(overlap) == encode(batch["overlap_with_prior"]),
            "keep or overlap drift",
        )
        if keep or study in fresh.PINS:
            pin = fresh.pin_for(study)
            require(
                pin.inline_decisions and pin.issuance_sha256 == batch["sha256"]
                and pin.program == index["scope"]["program"] and pin.decisions == len(summary["decisions"])
                and all(getattr(pin, k) == batch[k] for k in ("bank", "revision", "order", "evidence", "issued")),
                "private study pin drift",
            )
            if keep:
                yield pin, summary["signature"], signed, set(keep)
    union = dict(raw_issued=issued, unique_cells=len(cells), dual_unique=len(first), first_seen_order=digest(first))
    require(
        encode(union) == encode(index["union"]) and index["multiple_sdks"] is (len(sdks) > 1)
        and index["shortfall"] == max(0, TARGET - len(first)),
        "global first-seen order or totals drift",
    )


def _sample(row, pin, signature, decision, nodes):
    require(
        all(row[k] == getattr(pin, k) for k in ("bank", "evidence", "revision", "order", "program"))
        and all(_sha(row[k]) for k in ("part", "receipt", "prefix_receipt", "proof", "public_digest"))
        and row["world"] == signature["world"] and row["source_id"] == signature["source"]
        and row["publication"] == decision["publication"]
        and all(_uint(row[k]) and row[k] == decision[field] for k, field in (
            ("source_index", "index"), ("index", "index_in_bank"), ("mine_seed", "mine_seed")))
        and _uint(row["offset"]) and row["offset"] == row["index"] % 64
        and _uint(row["ordinal"]) and 1 <= row["ordinal"] <= 14
        and row["family"] == "eggcc" and row["kind"] == "Primitive"
        and _uint(row["run"]) and _uint(row["rule"]) and _uint(row["recipe"]) and row["recipe"] == row["rule"]
        and row["prefix"] == [] and row["overlay"] is None and type(row["goal"]) is list and row["goal"]
        and type(row["refs"]) is list and len(row["sizes"]) == 1 + len(row["refs"])
        and all(type(n) is int and n > 0 for n in row["sizes"]),
        "sample origin or receipt drift",
    )
    live = {uid for uid, table, fields in nodes}
    require(len(live) == len(nodes), "duplicate live port")
    rule, parents = row["rule"], []
    label = [["recipe", rule]]
    for address in row["refs"]:
        match = re.fullmatch(r"\((-?\d+),(\d+),(\d+)\)", address)
        require(match and address in live, "missing versioned parent")
        t, op, v = map(int, match.groups())
        require(t and t <= row["ordinal"] and fresh.ref((t, op, v)) == address, "invalid REF")
        parents.append(dict(address=dict(token=t, op=op), version=v))
        label.append(["port", [t, op, v]])
    key = [row["group"], digest([f"{pin.program}/{rule}", parents])]
    require(key == decision["key"] and digest(label) == row["label"], "ordered Binding drift")


def _project(raw, pin, signature, decisions, keep, definitions, emitted):
    """Check the entire bank before accepting its subset, including discarded rows."""
    parts, locators, frames = [], [], {}
    positions = refs = 0
    tables = None
    with gzip.GzipFile(fileobj=BytesIO(raw), mode="rb") as stream:
        for line in stream:
            record = json.loads(line, object_pairs_hook=_fields)
            require(encode(record) + b"\n" == line, "noncanonical projection")
            kind = record[0]
            if kind in ("tables", "frame"):
                _, key, body = record
                require(_sha(key) and type(body) is list, "invalid definition")
                identity = (kind, key)
                fingerprint = sha256(line).digest()
                require(definitions.setdefault(identity, fingerprint) == fingerprint, "conflicting definitions")
                if kind == "tables":
                    require(key == pin.program and tables is None, "invalid program tables")
                    tables = line
                else:
                    require(tables and key not in frames, "invalid frame")
                    frames[key] = (line, body)
                continue
            i = len(locators)
            require(kind == "sample" and len(record) == 2 and i < pin.issued, "unexpected projected record")
            row = record[1]
            fid = row["frame"]
            require(fid in frames, "undefined frame")
            frame_line, nodes = frames[fid]
            _sample(row, pin, signature, decisions[i], nodes)
            if i % 64 == 0:
                parts.append([row["part"], 0])
            require(row["part"] == parts[-1][0], "part drift")
            parts[-1][1] += 1
            locators.append([fresh.VERSION, i, row["ordinal"], row["receipt"]])
            positions += row["ordinal"] + 1
            refs += len(row["refs"])
            if i in keep:
                for key, definition in ((("tables", pin.program), tables), (("frame", fid), frame_line)):
                    if key not in emitted:
                        emitted.add(key)
                        yield definition
                yield line
    require((len(locators), positions, refs) == (pin.issued, pin.positions, pin.refs), "bank counts drift")
    # Original bank.order hashes locators. The summary's order hashes Cell keys.
    meta = dict(signature={k: signature[k] for k in SIGNATURE}, parts=parts, issued=pin.issued, order=digest(locators))
    bank = sha256(json.dumps(meta, separators=(",", ":"), allow_nan=False).encode()).hexdigest()
    require(bank == pin.bank, "bank part or locator digest drift")


def export(index_path, index_sha256, gzip_dir, summary_dir, manifest_sha256):
    index = json.loads(_pinned(index_path, index_sha256), object_pairs_hook=_fields)
    manifest = json.loads(_pinned(gzip_dir / "sha256.json", manifest_sha256), object_pairs_hook=_fields)
    require(type(manifest) is dict and all(map(_sha, manifest.values())), "invalid gzip manifest")
    buf, definitions, emitted = BytesIO(), {}, set()
    with gzip.GzipFile(fileobj=buf, mode="wb", compresslevel=1, mtime=0) as out:
        for pin, signature, signed, keep in _batches(index, summary_dir):
            require(pin.name in manifest, "missing gzip pin")
            data = _pinned(gzip_dir / (pin.name + ".jsonl.gz"), manifest[pin.name])
            out.writelines(_project(data, pin, signature, signed, keep, definitions, emitted))
    return buf.getvalue()


if __name__ == "__main__":
    if len(sys.argv) != 6:
        raise SystemExit("Expected /ABS/kept.json INDEX_SHA256 /ABS/GZIP_DIR /ABS/SUMMARY_DIR GZIP_MANIFEST_SHA256")
    try:
        result = export(Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3]), Path(sys.argv[4]), sys.argv[5])
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, OSError, EOFError, zlib.error):
        raise SystemExit("Invalid or incompatible pinned fresh projections") from None
    sys.stdout.buffer.write(result)
