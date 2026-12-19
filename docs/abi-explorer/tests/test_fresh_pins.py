"""Metadata checks only. No SQLite import, study folder or sample is needed."""

from copy import deepcopy
from dataclasses import replace
import unittest
from unittest.mock import patch

from offline import fresh_export as exporter


ORIGINAL = "unified-fresh-f9KaMRlSnIwx"


def metadata():
    """Small decision ledger without any training data or projected rows."""
    draws = [
        dict(index=7, index_in_bank=0, key=["a", "b"], diagnostic="productive"),
        dict(index=5, diagnostic="productive", excluded="repeat_ancestry"),
        dict(index=3, index_in_bank=1, key=["c", "d"], diagnostic="productive"),
    ]
    order = exporter.digest([draws[0]["key"], draws[2]["key"]])
    pin = replace(
        exporter.PINS[ORIGINAL],
        name="Fresh-Example",
        order=order,
        issued=2,
        positions=4,
        refs=3,
        decisions=3,
        inline_decisions=True,
    )
    program = dict(initial=[])
    signature = dict(
        program=pin.program,
        version="ds-fresh/1",
        abi="compose-e/1",
        split="train",
        world=exporter.digest([pin.program, program["initial"]]),
    )
    summary = dict(
        status="VERIFIED_SHARD",
        revision=pin.revision,
        bank=pin.bank,
        evidence=pin.evidence,
        order=order,
        issued=pin.issued,
        signature=signature,
        release=None,
        training_exposure=None,
        independent_validation=None,
        counts=dict(selected=len(draws)),
        decisions=deepcopy(draws),
    )
    bank = dict(issued=pin.issued, signature=deepcopy(signature))
    fields = ("signature", "bank", "revision", "issued", "order")
    evidence = {k: deepcopy(summary[k]) for k in fields}
    evidence["discovery"] = dict(
        decisions=draws, discovery_receipts=[dict(source_index=d["index"]) for d in draws]
    )
    return pin, summary, bank, evidence, program


class FreshPinTest(unittest.TestCase):
    def test_all_registered_studies_require_their_own_receipts(self):
        for study in exporter.PINS:
            with self.subTest(study=study):
                pin = exporter.pin_for(study)
                self.assertEqual(pin.inline_decisions, study != ORIGINAL)

    def test_exact_study_and_distinct_replay_names(self):
        original = exporter.pin_for(ORIGINAL)
        self.assertEqual((original.issued, original.positions, original.refs), (18, 196, 26))
        self.assertFalse(original.inline_decisions)
        with self.assertRaises(ValueError):
            exporter.pin_for(ORIGINAL + "-unregistered")
        # A program, bank or witness may recur. Only the replay name has to be unique.
        other = replace(original, name="Fresh-Example", inline_decisions=True)
        with patch.dict(exporter.PINS, {"second": other}):
            self.assertIs(exporter.pin_for("second"), other)
            self.assertIs(exporter.pin_for(ORIGINAL), original)
        for pin in (
            original,
            replace(other, issuance_sha256="bad"),
            replace(other, ledger_sha256="g" * 64),
            replace(other, issued=True),
            replace(other, decisions=0),
        ):
            with patch.dict(exporter.PINS, {"second": pin}), self.assertRaises(ValueError):
                exporter.pin_for("second")

    def test_legacy_and_inline_receipts_preserve_issued_order(self):
        pin, summary, *rest = metadata()
        rows, proofs = exporter.verify_metadata(pin, summary, *rest)
        self.assertEqual([d["index"] for d in rows], [7, 3])
        self.assertEqual(set(proofs), {3, 5, 7})
        del summary["decisions"]
        with self.assertRaisesRegex(ValueError, "decision log"):
            exporter.verify_metadata(pin, summary, *rest)
        legacy = replace(pin, inline_decisions=False)
        self.assertEqual(exporter.verify_metadata(legacy, summary, *rest), (rows, proofs))

    def test_excluded_draw_is_also_pinned(self):
        pin, summary, *rest = metadata()
        summary["decisions"][1]["excluded"] = "repeat_cell"
        with self.assertRaisesRegex(ValueError, "decision log"):
            exporter.verify_metadata(pin, summary, *rest)

    def test_mismatched_pins_and_order_fail_closed(self):
        pin, *parts = metadata()
        for key in ("revision", "bank", "evidence", "order", "program", "issued", "decisions"):
            value = 1 if key in ("issued", "decisions") else "0" * len(getattr(pin, key))
            with self.subTest(key=key), self.assertRaises(ValueError):
                exporter.verify_metadata(replace(pin, **{key: value}), *parts)
        summary, bank, evidence, program = parts
        summary["decisions"][0]["key"] = ["changed"]
        evidence["discovery"]["decisions"] = deepcopy(summary["decisions"])
        with self.assertRaisesRegex(ValueError, "issuance order"):
            exporter.verify_metadata(pin, summary, bank, evidence, program)
