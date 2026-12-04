import unittest

from eggfuse.ripsat.data import initial_rows
from eggfuse.ripsat.lessons import NoProductiveCore, build_full_lesson, repair_demonstrations, draft_restarts


class FullLessonTests(unittest.TestCase):
    def test_core_to_donor_and_repair(self):
        x = ("RipenInput", 7)
        rows = initial_rows([("Diff", x, ("Sin", x)), ("Diff", x, ("Cos", x))])
        lesson = build_full_lesson(rows)
        stages = lesson["stages"]
        self.assertEqual(stages[-1]["initial"], rows)
        self.assertEqual(lesson["donor_uid"], stages[-1]["uid"])
        self.assertTrue(lesson["dl"])
        self.assertTrue(lesson["playgrounds"])
        for prev, stage, playground in zip(stages, stages[1:], lesson["playgrounds"]):
            self.assertLess(set(prev["source_ids"]), set(stage["source_ids"]))
            self.assertEqual(len(prev["initial"]) + 1, len(stage["initial"]))
            self.assertEqual(playground, {"uid": stage["uid"], "initial": stage["initial"]})
        q = stages[-1]["requests"][0]
        draw = dict(q, symbols=4)
        checkpoints = draft_restarts(stages[-1], [draw, draw])
        self.assertEqual(checkpoints[0]["offline"]["remaining"], 2)
        self.assertEqual(checkpoints[-1]["playground"]["consumed_draws"], 1)
        self.assertEqual(checkpoints[-1]["offline"]["remaining"], 1)
        self.assertNotIn("completion", checkpoints[-1]["playground"])
        bad = dict(q, parents=list(reversed(q["parents"])))
        repairs = repair_demonstrations(rows, [bad])
        self.assertTrue(repairs)
        for r in repairs:
            self.assertEqual(r["draft"], [])
            self.assertEqual(r["frames"][-1]["run"], r["run"])
            self.assertGreater(r["gain"], 0)
            self.assertGreater(r["effective_ops"], 0)
            self.assertEqual(r["target"]["token"], bad["token"])

    def test_unsupported_donors(self):
        x = ("RipenInput", 7)
        with self.assertRaises(NoProductiveCore):
            build_full_lesson(initial_rows([x]))
        rows = initial_rows([("Sin", x)])
        with self.assertRaisesRegex(ValueError, "multiple producers"):
            build_full_lesson(rows + rows[:1])
        rows[-1]["values"][0] = rows[-1]["values"][-1]
        with self.assertRaisesRegex(ValueError, "Cyclic"):
            build_full_lesson(rows)
