"""Regression checks on terminal CE, public memory lifetime, and matched policy draws."""

import random
import unittest

import numpy as np
import torch

from calculus_model import CalculusPointer, batch
from calculus_public import public_frames
from calculus_rollout import page
from train_one_round import tensor_rows


def frame():
    a = {"token": -1, "op": 0}
    return {
        "run": 1,
        "retired": [],
        "updates": [[a, {"table": 0, "version": 0}]],
        "observed_fields": [[a, 0, [{"Eq": 3}]]],
    }


class Contracts(unittest.TestCase):
    def setUp(self):
        torch.set_num_threads(1)
        torch.manual_seed(23)
        self.m = CalculusPointer(2, 2, True)
        self.x = [[1, 3, 4, 0], [1, 2, 3, 0]]
        self.cell = (1, 0, 1)

    def test_ce_full_joint_and_end(self):
        x = [self.x, self.x]
        mem = self.m.memory(tensor_rows(x))
        expected = (
            -self.m.log_joint(mem, torch.tensor([(0, *self.cell)]))[0]
            - mem[-1][1].log_softmax(0)[-1]
        ) / 2
        got = self.m.completion_loss(x, [[], []], [[self.cell], []], [False, True])
        torch.testing.assert_close(got, expected)
        got.backward()
        self.assertGreater(float(self.m.choose.weight.grad[-1].norm()), 0.0)
        with self.assertRaises(ValueError):
            self.m.completion_loss([self.x], [[]], [[]], [False])

    def test_full_history_not_an_end_label(self):
        for seed in range(16):
            _, hs, ys, stop = batch(
                [(1, self.x, [self.cell], False)], random.Random(seed), True
            )
            self.assertEqual((hs, ys, stop), ([[]], [[self.cell]], [False]))

    def test_empty_draft_only_and_no_end_on_wire(self):
        with torch.no_grad():
            self.m.choose.weight.zero_()
            for logit, should_stop in [(100, True), (-100, False)]:
                self.m.choose.bias[-1] = logit

                def generate(policy):
                    return page(
                        self.m,
                        frame(),
                        policy,
                        8,
                        torch.Generator().manual_seed(31),
                        torch.Generator().manual_seed(71),
                        np.random.default_rng(71),
                        0,
                    )

                auto = generate("autonomous")
                fixed = generate("fixed")
                self.assertEqual(auto[2], should_stop)
                if should_stop:
                    self.assertEqual(auto[0], [])
                else:
                    self.assertEqual(auto[0], fixed[0])
                self.assertTrue(all(t["rule"] < 2 for t in fixed[0]))
                self.assertLessEqual(len(fixed[0]), 2)  # only two named requests here

    def test_version_lifetime(self):
        f = frame()
        a = f["updates"][0][0]
        fs = list(
            public_frames(
                [
                    f,
                    {
                        **f,
                        "run": 2,
                        "updates": [[a, {"table": 0, "version": 1}]],
                        "observed_fields": [[a, 1, [{"Eq": 2}]]],
                    },
                    {"run": 3, "retired": [a], "updates": [], "observed_fields": []},
                ]
            )
        )
        self.assertEqual(fs[0]["observed_fields"][0][1], 0)
        self.assertEqual(fs[1]["observed_fields"][0][1], 1)
        self.assertEqual(fs[2]["updates"], [])
        self.assertEqual(fs[2]["observed_fields"], [])


if __name__ == "__main__":
    unittest.main()
