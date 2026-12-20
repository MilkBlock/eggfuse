"""In-memory replay fixtures, independent of any installed inventory or local studies."""

import gzip
from hashlib import sha256
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from offline import index_metadata as builder


def projection(*samples):
    records = [["tables", "program", []], ["frame", "fid", []]]
    for group, rule, run, refs in samples:
        row = dict(group=group, kind="Primitive", rule=rule, run=run, refs=list(refs))
        records.append(["sample", row])
    return gzip.compress(b"".join(builder.index_export.encode(record) + b"\n" for record in records), mtime=0)


class IndexMetadataTest(unittest.TestCase):
    def test_hint_scope_survives_without_individual_keys(self):
        sig = dict(world="a"*64, native="b"*64)
        hint = dict(sig, first_seen_order="c"*64, ancestries=["d"*64, "e"*64])
        req = dict(ranking_prior=hint, prefer_unseen=False, finish_pair=True, eligibility="visible")
        summary = dict(signature=sig, request=req)
        display = builder.display_request(summary)
        self.assertEqual(display["ranking_prior"], dict(sig, first_seen_order="c"*64, count=2))
        self.assertIs(display["prefer_unseen"], False)
        self.assertEqual(len(hint["ancestries"]), 2)
        for change in (dict(world="1"*64), dict(ancestries=[]), dict(ancestries=["d"*64]*2)):
            with self.assertRaises(ValueError):
                builder.display_request(dict(summary, request=dict(req, ranking_prior=dict(hint, **change))))

    def test_only_a_third_slot_alternative_counts_at_fixed_first_two(self):
        data = projection(
            ("a", 1, 2, "ABCD"), ("a", 1, 2, "ABCE"),  # fourth only
            ("b", 1, 2, "ABC"), ("b", 1, 2, "AXY"),    # second only
            ("c", 1, 2, "ABC"), ("c", 1, 2, "ABD"),    # third
            ("d", 1, 2, "ABCX"), ("d", 1, 2, "ABDY"),  # third in a longer call
        )
        self.assertEqual(builder._statistics(data), dict(
            draws=dict(all=8, fork=8, late=8), shape=dict(three=8, fork3=4),
            arity={"3": 4, "4": 4}, refs=28, rules=1,
        ))

    def test_count_each_record_once_across_forks_and_include_repeated_refs(self):
        data = projection(
            ("g", 1, 1, "AAA"), ("g", 1, 1, "AAB"),
            ("g", 1, 1, "ABC"), ("g", 1, 2, "BCC"),
            ("g", 2, 1, "DAA"), ("other", 1, 1, "DAA"), ("other", 3, 1, ""),
        )
        self.assertEqual(builder._statistics(data), dict(
            draws=dict(all=7, fork=4, late=3), shape=dict(three=6, fork3=2),
            arity={"0": 1, "3": 6}, refs=18, rules=3,
        ))

    def setUp(self):
        self.index = Path("/kept.json")
        self.receipt = Path("/receipts") / "unified-fresh-000000000001.json"
        self.request = dict(seed=17, rounds=8, draws=4)
        summary = json.dumps(dict(request=self.request, decisions=[])).encode()
        self.fields = dict(bank="b", order="o", evidence="e", issued=4, revision="r", keep=[1, 3])
        self.summary_sha = sha256(summary).hexdigest()
        doc = dict(
            scope=dict(program="program", world="world"),
            union=dict(first_seen_order="order", raw_issued=7, unique_cells=4, dual_unique=2),
            batches=[
                dict(study=self.receipt.stem, sha256=self.summary_sha, **self.fields),
                dict(study="unified-fresh-000000000002", keep=[]),
            ],
        )
        raw = json.dumps(doc).encode()
        self.files = {self.index: raw, self.receipt: summary}
        self.args = self.index, sha256(raw).hexdigest(), Path("/slices"), self.receipt.parent, "f" * 64
        self.data = projection(("group", 1, 1, "AB"), ("group", 1, 2, "AC"))

    def test_uses_pinned_export_and_preserves_original_positions(self):
        with patch.object(builder.index_export, "export", return_value=self.data) as export, patch.object(
            builder.index_export, "_read", side_effect=self.files.__getitem__
        ):
            result = builder.metadata(*self.args)
        export.assert_called_once_with(*self.args)
        self.assertEqual(result, dict(
            version="fresh-replay-index/1", published=False, release=None,
            training_authority=False, training_exposure=None, independent_validation=None,
            index=self.args[1], sha256=sha256(self.data).hexdigest(), order="order",
            program="program", world="world", studies=2,
            counts=dict(raw_issued=7, unique_cells=4, dual_unique=2),
            draws=dict(all=2, fork=2, late=2), shape=dict(three=0, fork3=0),
            arity={"2": 2}, refs=4, rules=1,
            sources=[dict(summary=self.summary_sha, request=self.request, **self.fields)],
        ))

    def test_changed_index_or_request_between_reads_is_rejected(self):
        for path, raw in self.files.items():
            with self.subTest(path=path), patch.dict(self.files, {path: raw + b" "}), patch.object(
                builder.index_export, "export", return_value=self.data
            ), patch.object(builder.index_export, "_read", side_effect=self.files.__getitem__):
                with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                    builder.metadata(*self.args)

    def test_failed_export_or_wrong_projection_count_never_produces_manifest(self):
        with patch.object(builder.index_export, "export", side_effect=ValueError("bank drift")):
            with self.assertRaisesRegex(ValueError, "bank drift"):
                builder.metadata(*self.args)
        with patch.object(builder.index_export, "export", return_value=projection()), patch.object(
            builder.index_export, "_read", side_effect=self.files.__getitem__
        ):
            with self.assertRaisesRegex(ValueError, "inconsistent replay scope"):
                builder.metadata(*self.args)


if __name__ == "__main__":
    unittest.main()
