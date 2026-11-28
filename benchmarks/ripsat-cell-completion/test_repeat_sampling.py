import unittest

import numpy as np
import torch

from repeat_sampling import Remaining, finish_without_replacement
from train_one_round import Pointer


class FullRequestSampling(unittest.TestCase):
    def test_residual_leaf_probabilities_and_exhaustion(self):
        # Two rules with two leaves each. Removing (0,1) leaves the (1,1) request.
        root = Remaining([0.8, 0.2])
        for r, weights in enumerate(([0.25, 0.75], [0.4, 0.6])):
            root.children[r] = Remaining(weights)
        root.children[0].update(1)
        root.update(0)
        available = np.concatenate(
            [
                root.mass[r] / root.mass.sum() * child.mass / child.mass.sum()
                for r, child in root.children.items()
            ]
        )
        np.testing.assert_allclose(available, np.array([0.2, 0.0, 0.08, 0.12]) / 0.4)
        root.children[0].update(0)
        root.update(0)
        self.assertEqual(root.mass[0], 0.0)

    @torch.inference_mode()
    def test_full_ordered_bindings_exhaust_and_reset(self):
        torch.manual_seed(31)
        model = Pointer(2, 2).eval()
        memory = model.memory(torch.tensor([[[1, 4, 0, 0], [1, 5, 0, 0]]]))
        expected = {(0, i, -1) for i in range(2)} | {
            (1, i, j) for i in range(2) for j in range(2)
        }
        prior = [(1, 0, 1)]
        extra, _ = finish_without_replacement(
            model, memory, [1, 2], prior, 99, np.random.default_rng(2)
        )
        self.assertEqual(len(extra), 5)
        self.assertEqual(set(extra), expected - set(prior))
        fresh, _ = finish_without_replacement(
            model, memory, [1, 2], [], 6, np.random.default_rng(2)
        )
        self.assertEqual(set(fresh), expected)
