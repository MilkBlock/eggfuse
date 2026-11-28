"""Contracts for training on unordered, unsubmitted complete Cell histories."""

import random
import unittest

import torch

from subset_model import SubsetPointer
from subset_train import subset
from train_one_round import Pointer, tensor_rows


class SubsetTests(unittest.TestCase):
    def setUp(self):
        torch.manual_seed(101)
        torch.set_num_threads(1)
        self.m = SubsetPointer(2, 2)
        self.x = [[1, 1, 2, 0], [2, 2, 1, 0], [1, 2, 3, 0]]
        self.y = [(0, 0, -1), (0, 2, -1), (1, 1, 0)]
        self.mem = self.m.memory(tensor_rows([self.x]))

    def test_empty_history_keeps_old_full_probabilities(self):
        baseline = Pointer(2, 2)
        baseline.load_state_dict(self.m.state_dict())
        ce0, _ = baseline.loss([(self.x, self.y)])
        ce, _ = self.m.objective([self.x], [[]], [self.y])
        torch.testing.assert_close(ce, ce0)

    def test_history_permutation_and_batch_padding(self):
        a, b = self.y[:2]
        first = self.m.read_draft(self.mem, [[a, b]])
        second = self.m.read_draft(self.mem, [[b, a]])
        for x, y in zip(first, second):
            torch.testing.assert_close(x, y)
        xy = self.m.read_draft(
            self.m.memory(tensor_rows([self.x, self.x[:2]])), [[b, a], []]
        )
        for x, y in zip(xy, first):
            torch.testing.assert_close(x[:1], y, rtol=1e-5, atol=1e-6)
        self.assertTrue(torch.equal(xy[2][1], torch.tensor([True, True, False])))

    def test_joint_unlikelihood_and_scope(self):
        a, b, c = self.y
        histories = [[a, c]]
        obj, ce = self.m.objective([self.x], histories, [[b]], 1.0)
        lp = self.m.log_joint(
            self.m.read_draft(self.mem, histories), torch.tensor([(0, *a), (0, *c)])
        )
        torch.testing.assert_close(obj - ce, -torch.log1p(-lp.exp()).mean())
        obj.backward()
        self.assertTrue(
            all(
                p.grad is not None and p.grad.isfinite().all()
                for p in self.m.parameters()
            )
        )
        with self.assertRaises(ValueError):
            self.m.objective([self.x], [self.y], [[]])

    def test_subset_supervision(self):
        for seed in range(16):
            _, hs, ys = subset([("uid", self.x, self.y)], random.Random(seed), "subset")
            self.assertTrue(ys[0])
            self.assertFalse(set(hs[0]) & set(ys[0]))
            self.assertEqual(set(self.y), set(hs[0] + ys[0]))


if __name__ == "__main__":
    unittest.main()
