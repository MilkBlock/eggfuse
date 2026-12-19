"""Local evidence and the newest versioned Markdown tables must refer to the same inventory."""

import json
import unittest
from copy import deepcopy
from pathlib import Path

from replay.releases import (
    ALL_SEGMENTS,
    CATALOG,
    ISSUANCES,
    SEGMENTS,
    segments_from,
    segments_with_issuances,
)

PAGE = Path(__file__).resolve().parents[2] / "abi-contracts" / "dataset-quality.json"


def rows(markdown, prefix="DS"):
    for line in markdown.splitlines():
        if line.startswith("| " + prefix):
            name, *columns = (value.strip() for value in line.strip("|").split("|"))
            yield name, columns


class EvidenceTest(unittest.TestCase):
    def test_pool_counts_and_receipt_prefixes_match_the_contract(self):
        current = json.loads(PAGE.read_text(encoding="utf8"))["versions"][0]
        topics = {entry["id"]: entry["description"] for entry in current["interfaces"]}
        table = dict(rows(current["summary"]))
        shares = dict(rows(topics["coverage"]))
        lineage = dict(rows(topics["lineage"]))
        self.assertEqual(set(table), set(CATALOG["datasets"]))
        for name, item in CATALOG["datasets"].items():
            with self.subTest(name=name):
                self.assertEqual(table[name][0], format(item["pool"], ","))
                self.assertIn(format(item["count"], ","), table[name][-1])
                self.assertIn(f"dataset={name}&panel=quality", table[name][-1])
                self.assertEqual(
                    lineage[name], ["`" + item[key][:8] + "`" for key in ("release", "order")]
                )
                largest = item["largest"]["count"]
                self.assertIn(format(largest, ","), topics["coverage"])
                self.assertEqual(shares[name][-1], format(largest / item["pool"], ".2%"))
                if "increment" in item:
                    self.assertIn(item["increment"][:8], topics["lineage"])

    def test_independent_shard_keeps_its_own_counts_and_receipts(self):
        name = "Fresh-EggCC"
        self.assertNotIn(name, SEGMENTS)
        self.assertEqual(SEGMENTS.keys(), CATALOG["datasets"].keys())
        self.assertEqual({k: ALL_SEGMENTS[k] for k in SEGMENTS}, SEGMENTS)
        shard, receipt = ALL_SEGMENTS[name], ISSUANCES[name]
        self.assertEqual(
            (shard.count, shard.pool, shard.release, shard.ancestors), (18, None, None, ())
        )
        self.assertEqual(shard.sha256, receipt["sha256"])
        for key in ("release", "training_exposure", "independent_validation"):
            self.assertIsNone(receipt[key])

        current = json.loads(PAGE.read_text(encoding="utf8"))["versions"][0]
        topic = next(i["description"] for i in current["interfaces"] if i["id"] == "fresh-eggcc")
        for key in ("bank", "order", "revision", "evidence", "program"):
            self.assertIn(receipt[key][:8], topic)
        counts = receipt["counts"]
        self.assertEqual(counts["productive"] - counts["repeat_ancestry"], receipt["issued"])
        metrics = ("candidates", "selected", "productive", "repeat_ancestry")
        link = "/reference?page=dataset-quality&review=off&dataset=" + name
        self.assertEqual(
            dict(rows(current["summary"], name))[name],
            [str(counts[k]) for k in metrics] + [f"[{shard.count}]({link})"],
        )
        self.assertEqual(
            dict(rows(topic, name))[name],
            [f"[{n}]({link}&mode={mode})" for mode, n in (("all", 18), ("fork", 5), ("late", 2))],
        )
        self.assertIn(link + "&id=Fresh-EggCC.adc716410aa3a760.1&step=3&target=1)", topic)

    def test_invalid_or_promoted_issuances_are_rejected(self):
        receipt = ISSUANCES["Fresh-EggCC"]
        for key in ("release", "training_exposure", "independent_validation"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                segments_with_issuances(SEGMENTS, {"Fresh-EggCC": {**receipt, key: 0}})
        invalid = [("revision", "bad"), ("bank", "g" * 64), ("issued", True), ("issued", 25)]
        for key, value in invalid:
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                segments_with_issuances(SEGMENTS, {"Fresh-EggCC": {**receipt, key: value}})
        with self.assertRaises(ValueError):
            segments_with_issuances(SEGMENTS, {"DS1": receipt})

    def test_malformed_evidence_is_rejected(self):
        for key, value in [
            ("order", "1234"),
            ("release", "g" * 64),
            ("ancestors", ["DS2-P"]),
            ("ancestors", ["DS1", "DS1"]),
            ("ancestors", ["DS1", "unknown"]),
            ("count", True),
            ("largest", {"count": 200000}),
        ]:
            with self.subTest(key=key, value=value):
                copy = deepcopy(CATALOG)
                copy["datasets"]["DS2-H"][key] = value
                with self.assertRaises(ValueError):
                    segments_from(copy)
