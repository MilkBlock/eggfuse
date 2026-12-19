"""The cross-study scope has no training or inherited-release semantics."""

from copy import deepcopy
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from check import UNPUBLISHED, check_contracts, check_inventory
from replay import Samples
from replay.inventory import (
    EXPANDED, INVENTORIES, META, NAME, POSITIONS, SEGMENTS, Inventory, inventory,
    load_inventories, require_row,
)
from replay.releases import ALL_SEGMENTS, Segment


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

    def test_optional_manifest_must_validate_its_own_receipt(self):
        self.assertIs(META, INVENTORIES[NAME].meta)
        self.assertIs(POSITIONS, INVENTORIES[NAME].positions)
        self.assertEqual(NAME, "Fresh-Union")
        self.assertEqual(EXPANDED, "Fresh-Expanded")
        for name, (meta, positions) in INVENTORIES.items():
            self.assertNotIn(name, ALL_SEGMENTS)
            self.assertEqual(positions, inventory(meta))
            self.assertEqual(SEGMENTS[name].sha256, meta["sha256"])
            self.assertEqual(SEGMENTS[name].count, meta["draws"]["all"])
            self.assertEqual(SEGMENTS[name].ancestors, ())

        bad = deepcopy(META)
        bad["shape"]["three"] += 1
        manifests = {"inventory.json": META, "expanded.json": bad}
        with patch.object(Path, "read_bytes", lambda p: json.dumps(manifests[p.name]).encode()):
            with patch.object(Path, "exists", return_value=False):
                self.assertEqual(list(load_inventories(Path("mock"))), [NAME])
            with patch.object(Path, "exists", return_value=True):
                with self.assertRaisesRegex(ValueError, EXPANDED):
                    load_inventories(Path("mock"))

    def test_invalid_denominators_and_roles_fail_before_loading_rows(self):
        for section, key, value in (
            ("draws", "late", True),
            ("draws", "all", 0),
            ("counts", "dual_unique", 0),
            ("shape", "fork3", 1000),
            ("arity", "3", 0),
        ):
            bad = deepcopy(META)
            bad[section][key] = value
            with self.subTest(section=section, key=key), self.assertRaises(ValueError):
                inventory(bad)
        batch, _ = POSITIONS[0]
        row = dict(batch, index=False, program=META["program"], world=META["world"])
        with self.assertRaises(ValueError):
            require_row(row, batch, 0, META)


def fixture(count):
    """In-memory inventories share one position but have different second-slot witnesses."""
    meta = deepcopy(META)
    meta["sources"] = meta["sources"][:count]
    for batch in meta["sources"]:
        batch["keep"] = [0]
    forks = count if count > 1 else 0
    meta.update(
        studies=count,
        index=str(count) * 64,
        order=str(count + 2) * 64,
        sha256=str(count + 4) * 64,
        counts=dict(raw_issued=sum(b["issued"] for b in meta["sources"]),
                    unique_cells=count, dual_unique=count),
        draws=dict(all=count, fork=forks, late=forks),
        shape=dict(three=0, fork3=0),
        arity={"2": count},
        refs=2 * count,
        rules=1,
    )
    return Inventory(meta, inventory(meta))


class OptionalInventoryTest(unittest.TestCase):
    def load(self, available, *, mismatch=False):
        scopes = {NAME: fixture(1), EXPANDED: fixture(2)}
        segments = {
            k: Segment(len(v.positions), None, None, k, v.meta["sha256"])
            for k, v in scopes.items()
        }
        files = {name + ".jsonl.gz": name for name in available}

        def records(path, segment):
            scope = scopes[files[path.name]]
            self.assertEqual(segment.sha256, scope.meta["sha256"])
            yield "tables", META["program"], [["Node", "relation", []]]
            frame = ["frame", "start", [[port, 0, {}] for port in "pab"]]
            yield "frame", "start", json.dumps(frame).encode()
            for i, (batch, index) in enumerate(scope.positions):
                row = {k: batch[k] for k in ("bank", "evidence", "order", "revision")}
                row.update(
                    world=META["world"], program=META["program"], index=index,
                    part="1" * 64, offset=i, group="group", frame="start", kind="Primitive",
                    rule=7, recipe=7, run=2, family="test", prefix=[], sizes=[1, 2, 2],
                    refs=["p", "a" if mismatch else "ab"[i]], goal=[[0, {}]],
                )
                yield "sample", row, json.dumps(["sample", row]).encode()

        with (
            patch.dict(INVENTORIES, scopes),
            patch.dict(SEGMENTS, segments),
            patch.object(Path, "is_file", lambda path: path.name in files),
            patch("replay.samples.checked_records", records),
            patch("replay.samples.panels", return_value={}),
        ):
            data = Samples(Path("mock"))
            self.assertEqual(set(data.scopes), set(available))
            for name in available:
                check_inventory(data, name)
                self.assertEqual(data.meta[name]["inventory"]["index"], scopes[name].meta["index"])
            if NAME in available and EXPANDED in available:
                old = data.sample(NAME, "all", NAME + ".1111111111111111.0")
                new = data.sample(EXPANDED, "all", EXPANDED + ".1111111111111111.0")
                self.assertEqual(old["source"], new["source"])
                self.assertEqual(len(old["groups"][0]["tokens"][2]["options"]), 1)
                self.assertEqual(len(new["groups"][0]["tokens"][2]["options"]), 2)
                with self.assertRaisesRegex(ValueError, "wrong release"):
                    data.sample(EXPANDED, "all", old["id"])
            if EXPANDED in available:
                other = data.sample(EXPANDED, "late", "", exclude=EXPANDED + ".1111111111111111.0")
                self.assertEqual(other["origin"]["summary"], scopes[EXPANDED].positions[1][0]["summary"])

    def test_each_scope_can_be_missing_or_loaded_independently(self):
        for names in ((), (NAME,), (EXPANDED,), (NAME, EXPANDED)):
            with self.subTest(names=names):
                self.load(names)

    def test_wrong_draw_scope_does_not_fall_back_to_the_original(self):
        with self.assertRaisesRegex(ValueError, "inventory draw counts differ"):
            self.load((NAME, EXPANDED), mismatch=True)

    def test_expanded_link_cannot_use_union_count_even_without_a_local_export(self):
        scopes = {NAME: fixture(1), EXPANDED: fixture(2)}
        link = "[1](/reference?page=dataset-quality&review=off&dataset=Fresh-Expanded&mode=all)"
        page = json.dumps({"versions": [{"summary": link}]})
        with (
            patch.dict(INVENTORIES, scopes),
            patch.dict(UNPUBLISHED, {k: v.meta for k, v in scopes.items()}),
            patch.object(Path, "read_text", return_value=page),
            self.assertRaisesRegex(AssertionError, "Fresh-Expanded.*2"),
        ):
            check_contracts(SimpleNamespace(channels={}))
