"""Control cells may only be attached to their own signed positive."""

import unittest
from copy import deepcopy
from unittest.mock import Mock

from replay.native_panel import _project, panels


def fixture():
    row = dict(receipt="a", run=2, rule=8, sizes=[3, 3], refs=["(1,0,1)", "(1,1,1)"])
    evidence = []
    for i, indexes in enumerate(((0, 1), (1, 2), (1, 1), (0, 2))):
        evidence.append(
            dict(
                ids=indexes,
                refs=[[1, j, 1] for j in indexes],
                positive_prefix=True,
                accepted=2 if i < 2 else 1,
                terminal_credit=int(i < 2),
                receipt="a",
                final="end" if i < 2 else "other",
                rejected={} if i < 2 else {"binding": 1},
            )
        )
    structural = dict(joint=True, complete_menu=True, complete_truth=False, domain=9, unobserved=5)
    pair = dict(
        width=2,
        paid_each=2,
        run=2,
        rule=8,
        choices=3,
        outcomes=evidence,
        panel=dict(varying=[1, 2], unresolved=0, structural=structural),
        fixed_final_witness=True,
    )
    return pair, row


class NativeMatrix(unittest.TestCase):
    def test_four_cells_only_one_replay(self):
        pair, row = fixture()
        result = _project(pair, row)
        self.assertEqual([o["accepted"] for o in result["outcomes"]], [True, True, False, False])
        self.assertEqual(result["outcomes"][0]["refs"], row["refs"])
        self.assertNotIn("receipt", result["outcomes"][1])

    def test_no_partial_or_false_negatives(self):
        pair, row = fixture()
        for idx, edits in (
            (0, {"receipt": "other"}),
            (1, {"final": "other"}),
            (2, {"positive_prefix": False}),
            (3, {"rejected": {"other": 1}}),
            (3, {"ids": [1, 1]}),
            (3, {"terminal_credit": 1}),
        ):
            bad = deepcopy(pair)
            bad["outcomes"][idx].update(edits)
            with self.subTest(idx=idx, edits=edits), self.assertRaises(ValueError):
                _project(bad, row)

    def test_ignore_unregistered_releases(self):
        self.assertEqual(panels(Mock(), "DS1", []), {})
