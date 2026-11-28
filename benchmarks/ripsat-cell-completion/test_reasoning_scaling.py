"""The accelerated mixed-state loss and expanded widths must preserve complete-Cell CE."""

import copy
import unittest

import numpy as np
import torch

from calculus_model import CalculusPointer
from reasoning_fit import SHAPES, loss_for


class ScalingContracts(unittest.TestCase):
    def test_mixed_window_ce_and_gradients(self):
        torch.manual_seed(19)
        torch.set_num_threads(1)
        x = [[[1, 2, 3, 0], [2, 1, 3, 0]], [[1, 4, 3, 0]], [[2, 1, 2, 0]]]
        dense = np.array([x[0], x[1] + [[0] * 4], x[2] + [[0] * 4]], dtype=np.int32)
        h = [[(3, 0, 1)], [], []]
        y = [[(1, 1, 0), (2, 1, 1)], [(0, 0, 0)], []]
        packed = (
            dense,
            [(0, *h[0][0])],
            [(i, *c, len(cs)) for i, cs in enumerate(y) for c in cs],
            [2],
            [],
        )
        for size in ("20k", "100k"):
            d, l, n = SHAPES[size]
            a = CalculusPointer(2, 8, True, width=d, layers=l, heads=n)
            b = copy.deepcopy(a)
            old = a.completion_loss(x, h, y, [False, False, True])
            new = loss_for(b, packed, "cpu")
            torch.testing.assert_close(old, new)
            old.backward()
            new.backward()
            for u, v in zip(a.parameters(), b.parameters(), strict=True):
                torch.testing.assert_close(u.grad, v.grad, atol=5e-6, rtol=5e-5)
