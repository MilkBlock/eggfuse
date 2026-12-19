"""Small topology and inventory tests with no runtime, portal or private samples."""

import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from replay import Samples
from replay.releases import SEGMENTS, checked_records
from replay.samples import continuations


class ReplayTest(unittest.TestCase):
    def test_repeated_ports_remain_ordered_in_the_parent_prefix(self):
        tree = continuations(
            [
                ("one", ("p", "p", "a")),
                ("two", ("p", "p", "b")),
                ("three", ("p", "a", "p")),
                ("four", ("p", "p", "a")),
            ]
        )
        self.assertEqual(tree["p", "p"], {"a": ["one", "four"], "b": ["two"]})
        self.assertEqual(tree["p", "a"], {"p": ["three"]})

    def test_incomplete_ancestry_does_not_offer_a_partial_combined_scope(self):
        # Use an empty index to exercise inventory construction independently of file decoding.
        def load(index, path, name):
            index.channels[name] = []
            index.meta[name] = {}

        def available(path):
            return path.name != "DS2-P.jsonl.gz"

        with patch.object(Samples, "_load", load), patch.object(Path, "is_file", available):
            index = Samples(Path("mock-exports"))
        self.assertIn("DS1-grid+", index.scopes)
        self.assertIn("DS2-H", index.scopes)
        self.assertNotIn("DS2-H+", index.scopes)

    def test_digest_mismatch_fails_before_decompression(self):
        source = Mock()
        source.read_bytes.return_value = b"not an export"
        with self.assertRaisesRegex(ValueError, "differs from the verified export"):
            list(checked_records(source, SEGMENTS["DS1"]))
