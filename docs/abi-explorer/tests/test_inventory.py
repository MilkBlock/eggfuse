"""The cross-study scope has no training or inherited-release semantics."""

from copy import deepcopy
import unittest

from replay.inventory import META, NAME, POSITIONS, SEGMENTS, inventory, require_row
from replay.releases import ALL_SEGMENTS


class InventoryTest(unittest.TestCase):
    def test_index_is_separate_and_resolves_all_positions(self):
        self.assertNotIn(NAME, ALL_SEGMENTS)
        self.assertIsNone(SEGMENTS[NAME].release)
        self.assertIsNone(SEGMENTS[NAME].pool)
        self.assertEqual(len(POSITIONS), META["counts"]["dual_unique"])
        self.assertEqual(len(POSITIONS), len({(b["bank"], i) for b, i in POSITIONS}))

    def test_no_promotions_or_duplicate_positions(self):
        for patch in (
            {"release": "DS1"},
            {"published": True},
            {"training_exposure": 0},
            {"independent_validation": True},
            {"training_authority": True},
        ):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                inventory(dict(META, **patch))
        bad = deepcopy(META)
        bad["sources"][0]["keep"][1] = bad["sources"][0]["keep"][0]
        with self.assertRaises(ValueError):
            inventory(bad)

    def test_source_and_index_drift(self):
        batch, pos = POSITIONS[0]
        row = dict(batch, index=pos, program=META["program"], world=META["world"])
        require_row(row, batch, pos, META)
        for field in ("order", "bank", "evidence", "revision", "world", "program", "index"):
            with self.subTest(field=field), self.assertRaises(ValueError):
                require_row(dict(row, **{field: None}), batch, pos, META)
