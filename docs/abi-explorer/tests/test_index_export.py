"""Synthetic projected records only. No database, study folder or service."""

import gzip
from hashlib import sha256
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from offline import index_export as exporter
from offline.fresh_pins import Pin


digest, encode = exporter.digest, exporter.encode
INDEX, GZIP, SUMMARY = Path("/kept.json"), Path("/gzip"), Path("/summaries")
PROGRAM = digest("program")
FRAME = ["frame", PROGRAM, [["(-1,0,2)", 0, {}], ["(1,0,0)", 0, {}]]]
TABLES = ["tables", PROGRAM, [["T", "table", []]]]
REFS = [[-1, 0, 2], [1, 0, 0]]
LABEL = digest([["recipe", 7], ["port", REFS[0]], ["port", REFS[1]]])
PARENTS = [dict(address=dict(token=t, op=op), version=v) for t, op, v in REFS]
CELL = digest([PROGRAM + "/7", PARENTS])


def sha(data):
    return sha256(data).hexdigest()


def study(n):
    return f"unified-fresh-{n:012}"


class IndexExportTest(unittest.TestCase):
    def setUp(self):
        self.files, self.pins, self.manifest = {}, {}, {}
        self.scope = dict(version="ds-fresh/1", abi="compose-e/1", split="train",
                          input_sha256=digest("input"), program=PROGRAM,
                          world=digest("world"), native=digest("native"))
        batches = [
            self.batch(1, "ab", [0, 1], exact=0, related=0),
            self.batch(2, "acd", [2], exact=1, related=1),
            # c was rejected on ancestry in batch 2 but still counts as seen.
            self.batch(3, "cd", [], exact=2, related=0),
        ]
        first = [[[digest(k), CELL], digest("ancestor-" + k)] for k in "abd"]
        self.index = dict(
            version="fresh-summary-index/1", status="CHECKED", single_world=True,
            target=10_000_000, shortfall=9_999_997, training_authority=False,
            training_exposure=None, release=None, independent_validation=None, published=False,
            scope=self.scope, batches=batches, multiple_sdks=True,
            union=dict(raw_issued=7, unique_cells=4, dual_unique=3, first_seen_order=digest(first)),
        )

    def batch(self, n, keys, keep, exact, related):
        size, revision = len(keys), f"{n:040x}"
        sig = dict(world=self.scope["world"], input_sha256=self.scope["input_sha256"],
                   version="ds-fresh/1", abi="compose-e/1", native=self.scope["native"],
                   sdk=digest(["sdk", n]), source=digest(["source", n]), split="train", program=PROGRAM)
        decisions = [
            dict(index_in_bank=i, key=[digest(k), CELL], path=digest(["path", k]),
                 ancestry=digest("ancestor-" + ("b" if k == "c" else k)),
                 diagnostic="productive", index=size - i, mine_seed=10, publication=digest(["pub", k]))
            for i, k in enumerate(keys)
        ]
        decisions.append(dict(index=0, path=digest("excluded"), publication=digest("x"),
                              mine_seed=10, diagnostic="productive", excluded="repeat_cell"))
        part = digest(["part", n])
        locators = [["ds-fresh/1", i, 1, digest(["receipt", k])] for i, k in enumerate(keys)]
        meta = dict(signature=sig, parts=[[part, size]], issued=size, order=digest(locators))
        bank = sha(json.dumps(meta, separators=(",", ":")).encode())
        fields = dict(bank=bank, revision=revision, evidence=digest(["evidence", n]),
                      order=digest([d["key"] for d in decisions[:-1]]))
        summary = dict(
            **fields, status="VERIFIED_SHARD", signature=sig, issued=size, release=None,
            training_exposure=None, independent_validation=None, counts=dict(selected=size + 1),
            decisions=decisions, request=dict(seed=10, rounds=1),
            funnel=dict(version="ds_issue_v1", target=10_000_000, selected=size + 1, candidates=10,
                        training_exposure=None, independent_validation=None, issued=size, issued_ancestries=size,
                        diagnostics={"productive": size + 1}, exclusions={"repeat_cell": 1}),
        )
        self.files[SUMMARY / (study(n) + ".json")] = raw = encode(summary)
        if keep:
            name = f"Fresh-{n}"
            self.pins[study(n)] = Pin(**fields, name=name, program=PROGRAM,
                                      issuance_sha256=sha(raw), ledger_sha256=digest("ledger"),
                                      issued=size, positions=2 * size, refs=2 * size, decisions=size + 1)
            records = [TABLES, FRAME]
            for i, k in enumerate(keys):
                fid = PROGRAM
                if k == "c":
                    fid = digest("unused-frame")
                    records.append(["frame", fid, FRAME[2]])
                row = dict(
                    **fields, frame=fid, part=part, index=i, offset=i, group=digest(k),
                    receipt=locators[i][-1], run=2, ordinal=1, program=PROGRAM, world=sig["world"],
                    source_id=sig["source"], source_index=size - i, mine_seed=10,
                    publication=decisions[i]["publication"], proof=digest("proof"),
                    prefix_receipt=digest("prefix"), public_digest=digest("public"), label=LABEL,
                    family="eggcc", kind="Primitive", recipe=7, rule=7, goal=[[0, {}]], overlay=None,
                    refs=["(-1,0,2)", "(1,0,0)"], sizes=[10, 2, 2], prefix=[],
                )
                records.append(["sample", row])
            self.pack(name, records)
        return dict(**fields, study=study(n), sdk=sig["sdk"], source=sig["source"], issued=size,
                    sha256=sha(raw), keep=keep,
                    overlap_with_prior=dict(repeat_cell=exact, repeat_ancestry_only=related,
                                            repeated=exact + related, added=len(keep)))

    def pack(self, name, records):
        data = gzip.compress(b"".join(encode(r) + b"\n" for r in records), mtime=0)
        self.files[GZIP / (name + ".jsonl.gz")] = data
        self.manifest[name] = sha(data)

    def unpack(self, name):
        return [json.loads(line) for line in gzip.decompress(self.files[GZIP / (name + ".jsonl.gz")]).splitlines()]

    def export(self, *, index_sha=None, manifest_sha=None):
        self.files[INDEX] = raw = encode(self.index)
        self.files[GZIP / "sha256.json"] = manifest = encode(self.manifest)
        with patch.dict(exporter.fresh.PINS, self.pins, clear=True), patch.object(
            exporter, "_read", side_effect=self.files.__getitem__
        ):
            return exporter.export(INDEX, index_sha or sha(raw), GZIP, SUMMARY, manifest_sha or sha(manifest))

    def test_keeps_exact_records_and_original_locators(self):
        data = self.export()
        self.assertEqual(data, self.export())
        rows = [json.loads(line) for line in gzip.decompress(data).splitlines()]
        self.assertEqual(rows, self.unpack("Fresh-1") + [self.unpack("Fresh-2")[-1]])
        self.assertEqual([row[1]["index"] for row in rows[2:]], [0, 1, 2])
        self.assertEqual(len(rows), 5)  # Same digest used as table and frame id.

    def test_pins_cover_all_inputs_including_skipped_summary(self):
        for arg in ("index_sha", "manifest_sha"):
            with self.subTest(arg=arg), self.assertRaisesRegex(ValueError, "SHA-256"):
                self.export(**{arg: "0" * 64})
        for path in (GZIP / "Fresh-2.jsonl.gz", SUMMARY / (study(3) + ".json")):
            with patch.dict(self.files, {path: self.files[path] + b" "}), self.assertRaisesRegex(ValueError, "SHA-256"):
                self.export()
        del self.pins[study(2)]
        with self.assertRaisesRegex(ValueError, "unregistered"):
            self.export()

    def test_unsafe_paths_invalid_pins_and_duplicate_keys(self):
        with self.assertRaisesRegex(ValueError, "absolute"):
            exporter._read(Path("relative.json"))
        with patch.object(Path, "resolve", return_value=SUMMARY), self.assertRaisesRegex(ValueError, "without links"):
            exporter._read(INDEX)
        with patch.object(exporter, "_read") as read, self.assertRaisesRegex(ValueError, "invalid SHA-256"):
            exporter._pinned(INDEX, "short")
        read.assert_not_called()
        with self.assertRaisesRegex(ValueError, "duplicate JSON"):
            json.loads('{"key": 1, "key": 1}', object_pairs_hook=exporter._fields)
        del self.manifest["Fresh-2"]
        with self.assertRaisesRegex(ValueError, "missing gzip pin"):
            self.export()

    def test_no_eligible_cell_requires_no_projection(self):
        path = SUMMARY / (study(3) + ".json")
        doc = json.loads(self.files[path])
        doc.update(status="NO_ELIGIBLE_CELL", bank=None, issued=0, decisions=[], counts={}, order=digest([]))
        doc["funnel"].update(issued=0, issued_ancestries=0, selected=0, candidates=0, diagnostics={}, exclusions={})
        self.files[path] = raw = encode(doc)
        batch = self.index["batches"][2]
        batch.update(issued=0, bank=None, order=digest([]), sha256=sha(raw))
        batch["overlap_with_prior"].update(repeat_cell=0, repeated=0)
        self.index["union"]["raw_issued"] = 5
        self.assertEqual(len(gzip.decompress(self.export()).splitlines()), 5)

    def test_ancestry_collisions_remain_seen_and_conflicts_fail(self):
        path = SUMMARY / (study(3) + ".json")
        summary = json.loads(self.files[path])
        for key, value, reason in (("ancestry", digest("different"), "conflicting ancestry"),
                                   ("index_in_bank", False, "signed identity")):
            with patch.dict(summary["decisions"][0], {key: value}):
                self.files[path] = encode(summary)
                self.index["batches"][2]["sha256"] = sha(self.files[path])
                with self.assertRaisesRegex(ValueError, reason):
                    self.export()

    def test_independent_keep_recount_and_order(self):
        for obj, field, value in (
            (self.index["batches"][1], "keep", [1]),
            (self.index["batches"][2]["overlap_with_prior"], "repeat_cell", 1),
            (self.index["union"], "unique_cells", 3),
            (self.index["union"], "first_seen_order", digest([])),
            (self.index, "training_authority", True),
        ):
            with patch.dict(obj, {field: value}), self.subTest(field=field), self.assertRaises(ValueError):
                self.export()

    def test_rehashed_gzip_cannot_replace_row_or_discarded_receipt(self):
        records = self.unpack("Fresh-2")
        for i, field, value in (
            (-1, "index", 0), (-1, "offset", 0), (-1, "publication", digest("x")),
            (-1, "order", digest([])), (-1, "source_index", 2), (-1, "refs", ["(1,0,0)", "(-1,0,2)"]),
            (2, "receipt", digest("drift")), (2, "part", digest("drift")), (2, "mine_seed", 11),
        ):
            with patch.dict(records[i][1], {field: value}), self.subTest(field=field), self.assertRaises(ValueError):
                self.pack("Fresh-2", records)
                self.export()

    def test_inconsistent_definitions_fail_even_when_digest_is_reused(self):
        for i in (0, 1):
            rows = self.unpack("Fresh-1")
            rows[i][2] = []
            self.pack("Fresh-2", rows[:2] + self.unpack("Fresh-2")[2:])
            with self.assertRaisesRegex(ValueError, "conflicting definitions"):
                self.export()


if __name__ == "__main__":
    unittest.main()
