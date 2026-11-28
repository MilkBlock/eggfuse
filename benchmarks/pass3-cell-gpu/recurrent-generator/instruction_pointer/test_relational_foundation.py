"""Regression tests for public state conditioning and cross-state complete Token likelihood."""

import unittest
import gzip
import pickle
import sqlite3

import torch

from relational_cell import RelationalCell
from relational_prefix_data import ReplayRows
from relational_train import backward_batch


def example():
    graph = type("TinyGraph", (), {})()
    graph.node_count = 6
    graph.indices = torch.arange(6)
    graph.labels = torch.tensor([8, 2, 4, 5, 7, 2])
    graph.edges = torch.tensor([[2, 3, 4], [0, 0, 1], [2, 3, 0]])
    graph.degree = (
        torch.bincount(graph.edges[1], minlength=6).clamp_min(1).sqrt()[:, None]
    )
    graph.root_rules = [0, 1]
    graph.roles = [[0, 0], []]
    graph.role_nodes = [[2, 3], []]
    graph.templates = torch.tensor([0, 1])
    graph.tables = torch.tensor([4])
    graph.links = {(0, 0, 1): [(0, 1)]}
    a, b = (120, 0, 1), (987, 1, 2)
    ports = [(a, 120, 0, 0, (19, 27), False, ()), (b, 987, 0, 0, (27, 19), False, (a,))]
    state = dict(
        ports=ports,
        menu=[0, 1],
        epoch=3,
        run=2,
        response=(0, 0, 0),
        rule_state={0: (1, True), 1: (2, False)},
        check_dirty=True,
    )
    zero = (1, ())
    pair = (0, (a, b))
    return graph, state, [pair, zero]


class RelationalCompletionTest(unittest.TestCase):
    def setUp(self):
        torch.manual_seed(71)
        torch.set_num_threads(1)
        self.net = RelationalCell(32, 1)
        self.graph, self.state, self.targets = example()

    def test_ragged_cross_state_values_and_gradients(self):
        small = dict(self.state, ports=[], menu=[1])
        zero = self.targets[-1]
        items = [(self.graph, self.state), (self.graph, small)]
        labels = [self.targets, [zero]]
        batched = self.net.complete(items, labels)
        loss = sum(-v.mean() for v in batched)
        loss.backward()
        grads = {
            n: p.grad.clone()
            for n, p in self.net.named_parameters()
            if p.grad is not None
        }
        self.net.zero_grad(set_to_none=True)
        for i in range(2):
            (expected,) = self.net.complete([items[i]], [labels[i]])
            torch.testing.assert_close(batched[i], expected)
            (-expected.mean()).backward()
        for n, p in self.net.named_parameters():
            if n in grads:
                torch.testing.assert_close(
                    grads[n], p.grad, rtol=1e-4, atol=2e-6, msg=n
                )

    def test_physical_owner_renaming_preserves_probabilities(self):
        s = self.state

        def move(ref):
            return (7777 - ref[0], *ref[1:])

        rows = [
            (move(r), 7777 - o, t, k, v, fw, tuple(map(move, parents)))
            for r, o, t, k, v, fw, parents in s["ports"]
        ]
        moved = [(t, tuple(map(move, refs))) for t, refs in self.targets]
        original, after = self.net.complete(
            [(self.graph, s), (self.graph, dict(s, ports=rows[::-1]))],
            [self.targets, moved],
        )
        torch.testing.assert_close(original, after)

    def test_receipts_are_context_only_and_dirty_is_soft(self):
        rec = [(2, 3, 0, self.targets[0][1], (234, 0, 1, 7))]
        state = dict(self.state, request_receipts=rec)
        h = self.net.graph(self.graph)
        before = self.net.observation(self.graph, self.state, h)
        after = self.net.observation(self.graph, state, h)
        self.assertEqual(len(after[1]), len(before[1]) + 1)
        self.assertEqual(after[3], [0, 1])
        self.assertEqual(before[-1], after[-1])
        (lp,) = self.net.complete([(self.graph, state)], [self.targets])
        self.assertTrue(torch.isfinite(lp).all())
        (-lp.mean()).backward()
        self.assertGreater(self.net.status.weight.grad.norm().item(), 0)
        self.assertGreater(self.net.relation_gain.grad.abs().item(), 0)

    def test_replay_rows_expose_only_pre_submit_receipts(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.execute("CREATE TABLE tape(path TEXT, payload BLOB)")
        receipts = [(2, 3, 0, (), (101, 0, 0, 0)), (2, 3, 1, (), (102, 0, 0, 0))]
        data = gzip.compress(pickle.dumps(([self.state], receipts)))
        db.execute("INSERT INTO tape VALUES(?,?)", ("native", data))
        rows = ReplayRows(
            [],
            db,
            [
                ("a", "native", "prog", "catalog", 0, 0, self.targets),
                ("b", "native", "prog", "catalog", 0, 1, self.targets),
            ],
        )
        self.assertEqual(rows[0][2]["request_receipts"], ())
        self.assertEqual(rows[1][2]["request_receipts"], tuple(receipts[:1]))
        self.assertNotIn("request_receipts", self.state)

    def test_microbatch_preserves_state_weighted_ce_and_clipped_update(self):
        from copy import deepcopy

        items = [(self.graph, dict(self.state, epoch=e)) for e in (3, 4, 5)]
        targets = [self.targets, self.targets[:1], self.targets]
        chunked = deepcopy(self.net)
        losses = []
        gradients = []
        for model, size in ((self.net, 3), (chunked, 2)):
            optimizer = torch.optim.AdamW(model.parameters(), lr=0.001)
            ce, _, _, _ = backward_batch(model, items, targets, "ce", size)
            gradients.append(
                {
                    k: p.grad.clone()
                    for k, p in model.named_parameters()
                    if p.grad is not None
                }
            )
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1)
            optimizer.step()
            losses.append(ce)
        self.assertAlmostEqual(*losses, places=5)
        for name, grad in gradients[0].items():
            torch.testing.assert_close(grad, gradients[1][name], atol=2e-6, rtol=1e-4)
        for (name, p), q in zip(
            self.net.named_parameters(), chunked.parameters(), strict=True
        ):
            # Adding the same key bias to every address shifts all logits equally.
            # Adam can amplify round-off in this unidentifiable direction.
            if name == "key.bias":
                continue
            if name.endswith("attention.in_proj_bias"):
                pq, _, pv = p.chunk(3)
                qq, _, qv = q.chunk(3)
                p, q = torch.cat((pq, pv)), torch.cat((qq, qv))
            torch.testing.assert_close(p, q, atol=2e-5, rtol=1e-4)
        expected = torch.cat(self.net.complete(items, targets))
        observed = torch.cat(chunked.complete(items, targets))
        torch.testing.assert_close(expected, observed, atol=2e-6, rtol=1e-5)


if __name__ == "__main__":
    unittest.main()
