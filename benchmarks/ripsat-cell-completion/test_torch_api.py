"""Contracts between the native Cell batch and ordinary PyTorch components."""

import json
import random
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import torch
from torch.utils.data import DataLoader

from eggfuse.ripsat.batching import collate_cells
from eggfuse.ripsat.evaluation import _execute
from eggfuse.ripsat.model import CalculusPointer
from eggfuse.ripsat.rollout import sign_requests


class TorchAPI(unittest.TestCase):
    def test_joint_objective_and_optimizer_step(self):
        torch.manual_seed(35)
        torch.set_num_threads(1)
        xs = [[[1, 1, 2, 3], [2, 1, 3, 4]], [[1, 1, 0, 0]], [[2, 2, 0, 0]]]
        ys = [[(0, 0, 1), (1, 1, 0), (2, 0, 1)], [(1, 0, 0)], []]
        states = list(zip(xs, ys, [False, False, True]))
        with patch("eggfuse.ripsat.batching.random", random.Random(5)):
            batch = next(
                iter(DataLoader(states, batch_size=3, collate_fn=collate_cells))
            )
        self.assertGreater(len(batch["draft"]), 0)
        histories = [[] for _ in states]
        labels = [[] for _ in states]
        for i, *token in batch["draft"].tolist():
            histories[i].append(tuple(token))
        for i, *token in batch["targets"].tolist():
            labels[i].append(tuple(token))
        a = CalculusPointer(2, 3, True)
        b = CalculusPointer(2, 3, True)
        b.load_state_dict(a.state_dict())
        weights = batch.pop("weights")
        new = -(a(**batch) * weights).sum() / len(states)
        old = b.completion_loss(xs, histories, labels, [False, False, True])
        torch.testing.assert_close(new, old)
        for model, loss in [(a, new), (b, old)]:
            loss.backward()
            torch.optim.SGD(model.parameters(), lr=0.1).step()
        for p, q in zip(a.parameters(), b.parameters(), strict=True):
            torch.testing.assert_close(p.grad, q.grad, atol=1e-6, rtol=1e-5)
            torch.testing.assert_close(p, q)

    def test_tensor_batch_keeps_variable_interfaces(self):
        rows = [[1, 2, 3, 4, 5]]
        cells = [(2,), (3, 0), (4, 0, 0, 0)]
        batch = collate_cells([(rows, [t], False) for t in cells])
        self.assertEqual(batch["rows"].shape, (3, 1, 5))
        self.assertEqual(
            batch["targets"].tolist(),
            [[0, 2, -1, -1, -1], [1, 3, 0, -1, -1], [2, 4, 0, 0, 0]],
        )
        signed = sign_requests(cells, [(10, 3, 1)], 2, 5)
        self.assertEqual([len(t["parents"]) for t in signed], [0, 1, 3])
        with self.assertRaises(ValueError):
            sign_requests([(2, -1)], [(10, 3, 1)], 1, 0)

    def test_native_boundary_accepts_plain_torch_module(self):
        model = torch.nn.Linear(2, 3)
        ref = {"token": -1, "op": 0}
        with tempfile.TemporaryDirectory() as tmp:
            frames = Path(tmp) / "frames"
            frames.write_text(
                json.dumps(
                    {
                        "run": 1,
                        "retired": [],
                        "updates": [[ref, {"version": 2}]],
                        "observed_fields": [],
                    }
                )
            )

            def run(initial, requests, through):
                if through == 1:
                    self.assertEqual(
                        requests, [{"token": 1, "rule": 0, "parents": [], "run": 1}]
                    )
                return {"final": [], "unused": 0, "counts": {}, "credit": {}}

            def sample(network, public, cap, generator):
                self.assertIs(network, model)
                self.assertEqual(set(public), {"run", "updates", "observed_fields"})
                return torch.zeros((cap, 1), dtype=torch.long)

            result = _execute(model, [], run, frames, 2, 71, sample, 2)
            self.assertEqual(result["reason"], "source_schedule")
            self.assertEqual(result["windows"][0]["raw"], [(0,), (0,)])
            self.assertEqual(len(result["tape"]), 1)

    def test_end_only_and_unknown(self):
        states = [([[1, 2, 0, 0]], [], True)]
        batch = collate_cells(states)
        model = CalculusPointer(2, 4, True)
        weights = batch.pop("weights")
        observed = model(**batch)
        expected = model(batch["rows"])[-1].log_softmax(-1)[:, -1]
        torch.testing.assert_close(observed, expected)
        self.assertEqual(weights.tolist(), [1.0])
        with self.assertRaises(ValueError):
            collate_cells([(states[0][0], [], False)])
