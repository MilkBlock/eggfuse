"""Small topology and inventory tests with no runtime, portal or private samples."""

import json
import unittest
from collections import defaultdict
from pathlib import Path
from unittest.mock import Mock, patch

from replay import Samples
from replay.releases import SEGMENTS, checked_records
from replay.samples import Record, continuations


def fixture(groups):
    """Small independent release scopes sharing a single public frame."""
    data = Samples.__new__(Samples)
    data.panels = {}
    data.roots = defaultdict(list)
    data.samples, data.members, data.channels, data.meta, data.scopes = {}, {}, {}, {}, {}
    data.tables = {"program": [["Node", "relation", []]]}
    data.frames = {"start": json.dumps(["frame", "start", [[port, 0, {}] for port in "pabc"]])}
    for name, entries in groups.items():
        data.channels[name] = []
        data.meta[name] = {}
        for uid, rule, refs in entries:
            row = dict(
                program="program", frame="start", goal=[[0, {}]], family="test", run=2,
                refs=list(refs), prefix=[], sizes=[4] * (len(refs) + 1), recipe=rule,
            )
            line = json.dumps(["sample", row]).encode()
            root = ("group", "Primitive", rule)
            data.samples[uid] = Record(name, line, root, tuple(refs))
            data.roots[root].append((uid, tuple(refs)))
            data.channels[name].append(uid)
        data._add_scope(name, [name])
    return data


class ReplayTest(unittest.TestCase):
    def test_third_slot_matches_the_ordered_first_two_not_the_last_fork(self):
        data = fixture({"A": [
            ("first", 1, "ppaa"), ("later", 1, "ppab"), ("third", 1, "ppba"),
            ("other-prefix", 1, "pba"), ("other-rule", 2, "ppb"),
            ("short", 1, "pp"), ("solo", 3, "ppp"),
        ]})
        pools = data.scopes["A"]
        self.assertEqual(set(pools["three"]), set(pools["all"]) - {"short"})
        self.assertEqual(set(pools["fork3"]), {"first", "later", "third"})
        self.assertEqual(data.meta["A"]["shapeOwn"], {"three": 6, "fork3": 3})
        self.assertEqual(data.meta["A"]["own"], {"all": 7, "fork": 5, "late": 5})
        view = data.sample("A", "fork3", "", exclude="first")
        self.assertIn(view["id"], {"later", "third"})
        third = view["groups"][0]["tokens"][3]
        self.assertEqual(third["slot"], 3)
        self.assertEqual({b["ref"]: b["count"] for b in third["options"]}, {"a": 2, "b": 1})

    def test_fourth_slot_or_repeated_witnesses_do_not_create_a_third_slot_fork(self):
        data = fixture({"A": [("one", 1, "ppaa"), ("two", 1, "ppab"), ("same", 1, "ppab")]})
        self.assertEqual(len(data.scopes["A"]["late"]), 3)
        self.assertEqual(data.meta["A"]["shapeOwn"], {"three": 3, "fork3": 0})
        with self.assertRaisesRegex(ValueError, "empty selection"):
            data.sample("A", "fork3", "")

    def test_inherited_witnesses_are_explicit_and_do_not_change_the_own_scope(self):
        data = fixture({"A": [("base", 1, "ppa")], "B": [("child", 1, "ppb")], "C": [("short", 1, "pp")]})
        data._add_scope("B+", ["A", "B"])
        self.assertEqual(data.meta["B"]["shapeCombined"], {"three": 2, "fork3": 2})
        self.assertEqual(data.meta["B"]["shapeOwn"], {"three": 1, "fork3": 0})
        self.assertEqual(data.meta["B"]["combined"], {"all": 2, "fork": 2, "late": 2})
        self.assertEqual(data.sample("B", "three", "")["id"], "child")
        self.assertEqual(data.sample("B+", "fork3", "", exclude="child")["id"], "base")
        with self.assertRaisesRegex(ValueError, "wrong release"):
            data.sample("B", "three", "base")
        for name, mode in (("B", "fork3"), ("C", "three"), ("C", "fork3")):
            with self.subTest(scope=name, mode=mode), self.assertRaisesRegex(ValueError, "empty selection"):
                data.sample(name, mode, "")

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
