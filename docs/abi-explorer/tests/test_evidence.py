"""Local evidence and the newest versioned Markdown tables must refer to the same inventory."""

import json
import unittest
from copy import deepcopy
from pathlib import Path

from replay.releases import CATALOG, segments_from

PAGE = Path(__file__).resolve().parents[2] / "abi-contracts" / "dataset-quality.json"


def rows(markdown):
    for line in markdown.splitlines():
        if line.startswith("| DS"):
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
