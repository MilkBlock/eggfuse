"""Control cells may only be attached to their own signed positive."""

import hashlib
import json
import unittest
from copy import deepcopy
from unittest.mock import MagicMock, Mock, patch

from replay.native_panel import PINS, _project, _tuple_panels, panels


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
        self.assertEqual(set(result), {"choices", "outcomes"})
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


def tuple_fixture():
    """A two-ended witness in reverse bank order and a completely excluded pair."""
    pair, _ = fixture()
    pair.update(
        rule=105, run=9, width=5, choices=6, crossed_slot=3,
        identical_positive_finals=False, productive_witness=True, fixed_final_witness=None,
    )
    panel = pair["panel"]
    panel.update(varying=[3, 4], combinations=4, productive=2, rejected_binding=2)
    panel["structural"].update(domain=6**5, unobserved=6**5 - 4)
    for index, obs in enumerate(pair["outcomes"]):
        ids = [3, 4, *obs["ids"], 5]
        obs.update(
            index=index if index < 2 else None, receipt=f"receipt{index}", final=f"end{index}",
            ids=ids, refs=[[1, j, 1] for j in ids],
        )
    excluded = deepcopy(pair)
    for obs in excluded["outcomes"][:2]:
        obs["index"] += 2
    probe = dict(
        version="ds_native_cross/2", probe_only=True, training_authority=False, model=None,
        complete_truth=False, independent_validation=None, attempted=2, confirmed_rejections=2,
        same_final_rejections=0, pairs=[pair, excluded],
    )
    signature = dict(world="world", program="program", source="source")
    identity = dict(bank="bank", evidence="evidence", revision="revision", order="order")
    data = dict(
        **identity, signature=signature, issued=2, status="VERIFIED_SHARD", cross=probe,
        independent_validation=None, release=None, training_exposure=None, decisions=[],
    )
    rows = []
    for index, source in enumerate((1, 0)):
        obs = pair["outcomes"][source]
        draw = dict(
            index=source, index_in_bank=index, diagnostic="productive",
            publication=f"pub{index}", key=["group", f"call{index}"],
        )
        data["decisions"].append(draw)
        row = dict(
            **identity, index=index, source_index=source, receipt=obs["receipt"],
            world="world", program="program", source_id="source", publication=draw["publication"],
            kind="Primitive", group="group", frame="start", prefix_receipt="history",
            rule=105, run=9, sizes=[225] + [6] * 5, refs=[f"(1,{j},1)" for j in obs["ids"]],
        )
        rows.append((f"row{index}", row))
    data["decisions"].extend(dict(index=i, excluded="repeat_ancestry") for i in (2, 3))
    return data, rows


class TupleMatrix(unittest.TestCase):
    def test_helper_evidence_must_match_its_own_clock(self):
        from replay.native_panel import _paired_panels
        data, rows = tuple_fixture()
        with self.assertRaises(ValueError):
            _paired_panels("Fresh-Tail", data, rows)
        for pair in data["cross"]["pairs"]:
            pair["run"] = 12
        for _, row in rows:
            row["run"] = 12
        self.assertEqual(len(_paired_panels("Fresh-Tail", data, rows)), 2)
        with self.assertRaises(ValueError):
            _paired_panels("Fresh-Direct", data, rows)

    def test_reordered_scope_requires_complete_original_banks(self):
        with self.assertRaises(ValueError):
            panels(MagicMock(), "Fresh-Routes", [])

    def test_both_issued_ends_are_current_in_their_own_view(self):
        data, rows = tuple_fixture()
        folder = MagicMock()
        path = folder / "Fresh-Tuples.native.json"
        path.is_file.return_value = False
        self.assertEqual(panels(folder, "Fresh-Tuples", rows), {})
        path.is_file.return_value = True
        raw = json.dumps(data).encode()
        path.read_bytes.return_value = raw
        with self.assertRaises(ValueError):
            panels(folder, "Fresh-Tuples", rows)
        digest = hashlib.sha256(raw).hexdigest()
        with patch.dict(PINS, {"Fresh-Tuples": digest}):
            result = panels(folder, "Fresh-Tuples", iter(rows))
        self.assertEqual(set(result), {"row0", "row1"})
        for uid, row in rows:
            panel = result[uid]
            self.assertEqual(panel["sha256"], digest)
            self.assertEqual(panel["choices"], 6)
            self.assertEqual(panel["varying"], [3, 4])
            self.assertIs(panel["fixedFinal"], False)
            outcomes = panel["outcomes"]
            self.assertEqual(outcomes[0]["refs"], row["refs"])
            self.assertNotEqual(outcomes[0]["final"], outcomes[1]["final"])
            self.assertEqual([o["accepted"] for o in outcomes], [True, True, False, False])
            self.assertTrue(all(len(o["refs"]) == len(o["ids"]) == 5 for o in outcomes))
        left, right = (result[k]["outcomes"] for k, _ in rows)
        self.assertEqual(left, [right[1], right[0], right[3], right[2]])

    def test_no_partial_pairs_or_unsigned_siblings(self):
        data, rows = tuple_fixture()
        with self.assertRaises(ValueError):
            _tuple_panels(data, rows[:1])
        for field in ("group", "bank", "frame", "prefix_receipt", "receipt", "refs", "publication",
                      "source_index", "world", "sizes", "rule", "run", "order", "revision"):
            bad = deepcopy(rows)
            bad[1][1][field] = "other"
            with self.subTest(field=field), self.assertRaises(ValueError):
                _tuple_panels(data, bad)
        data["decisions"][1]["key"][0] = rows[1][1]["group"] = "other"
        with self.assertRaises(ValueError):
            _tuple_panels(data, rows)

    def test_reject_wrong_final_slots_domain_or_binding(self):
        for section, key, value in (
            ("pair", "identical_positive_finals", True),
            ("pair", "fixed_final_witness", True),
            ("panel", "varying", [1, 2]),
            ("truth", "domain", 6**2),
            (0, "index", 2),
            (0, "final", "end1"),
            (1, "ids", [3, 4, 1, 2, 0]),
            (2, "index", 4),
            (2, "rejected", {"other": 1}),
            (2, "terminal_credit", 1),
            (3, "positive_prefix", False),
            (3, "ids", [3, 4, 1, 1, 5]),
        ):
            data, rows = tuple_fixture()
            pair = data["cross"]["pairs"][0]
            sections = dict(enumerate(pair["outcomes"]))
            sections.update(pair=pair, panel=pair["panel"], truth=pair["panel"]["structural"])
            sections[section][key] = value
            with self.subTest(section=section, key=key), self.assertRaises(ValueError):
                _tuple_panels(data, rows)


class BothSigned(unittest.TestCase):
    def setup_case(self):
        data, rows = tuple_fixture()
        data["issued"] = 4
        data["decisions"] = []
        positives = []
        pairs = []
        for rule, run in ((90,11), (91,7)):
            pair, _ = fixture()
            fixed = rule == 90
            pair.update(rule=rule, run=run, crossed_slot=1, productive_witness=True,
                        identical_positive_finals=fixed, fixed_final_witness=True if fixed else None)
            pair["panel"].update(combinations=4, productive=2, rejected_binding=2)
            for i, obs in enumerate(pair["outcomes"]):
                obs["index"] = len(positives) if i < 2 else None
                if i >= 2:
                    continue
                if not fixed and i:
                    obs["final"] = "distinct"
                j = len(positives)
                group = f"prior{rule}"
                obs["receipt"] = f"receipt{j}"
                data["decisions"].append(dict(index=j, index_in_bank=j, diagnostic="productive",
                                              publication=f"pub{j}", key=[group, f"call{j}"]))
                row = dict(rows[0][1], source_index=j, index=j, publication=f"pub{j}",
                           group=group, receipt=obs["receipt"], rule=rule, run=run, sizes=[105,3,3],
                           goal=[[7, {"0": 2 if fixed else j}]],
                           refs=[f"(1,{k},1)" for k in obs["ids"]])
                positives.append((f"id{j}",row))
            pairs.append(pair)
        data["cross"].update(same_final_rejections=1, pairs=pairs)
        return data, positives

    def test_signed_rows_are_bound_to_both_outcomes_in_each_direction(self):
        from replay.native_panel import _paired_panels
        data, rows = self.setup_case()
        result = _paired_panels("Fresh-Same90", data, rows)
        for i, (uid, row) in enumerate(rows):
            panel = result[uid]
            self.assertTrue(panel["bothSigned"])
            self.assertEqual(panel["fixedFinal"], i < 2)
            self.assertEqual(panel["outcomes"][0]["refs"], row["refs"])
            self.assertEqual(panel["outcomes"][1]["refs"], rows[i^1][1]["refs"])

    def test_endpoint_projection_and_control_must_each_match(self):
        from replay.native_panel import _paired_panels
        for key,value in (("goal", [[7, {"0": 1}]]), ("frame", "elsewhere"), ("source_index", 0)):
            data, rows = self.setup_case()
            rows[1][1][key] = value
            with self.assertRaises(ValueError):
                _paired_panels("Fresh-Same90", data, rows)
        data, rows = self.setup_case()
        data["cross"]["pairs"][0]["outcomes"][1]["final"] = "different"
        with self.assertRaises(ValueError):
            _paired_panels("Fresh-Same90", data, rows)
