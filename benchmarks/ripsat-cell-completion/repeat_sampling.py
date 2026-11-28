"""Frozen-state sampling. Work counts are neural matrix multiply-accumulates (MACs)."""

import numpy as np
import torch
from train_one_round import tensor_rows, encode


def encoder_macs(n, depth, rules, w=32):
    # Input projection, d*(QKV + output + two FFN + QK/AV), final keys and rule readout.
    return n * (56 * w + w * w) + depth * (8 * n * w * w + 2 * n * n * w) + w * rules


def pointer_macs(n, second=False, w=32):
    return (2 if second else 1) * w * w + n * w


class Remaining:
    """Conditional categorical node. Only prefixes already sampled acquire children."""

    def __init__(self, probs):
        self.probs = np.asarray(probs, dtype=np.float64)
        self.probs = self.probs / self.probs.sum()
        self.mass = self.probs.copy()
        self.children = {}

    def draw(self, rng):
        return int(rng.choice(len(self.mass), p=self.mass / self.mass.sum()))

    def update(self, i):
        # Re-sum surviving leaves, avoiding 1 - removed_mass cancellation in tails.
        self.mass[i] = (
            self.probs[i] * self.children[i].mass.sum() if i in self.children else 0.0
        )


def conditional_node(logits):
    return Remaining(logits.reshape(-1).double().softmax(0).numpy())


def finish_without_replacement(model, memory, sizes, prior, count, rng):
    h, k, m, p, logits = memory
    n = h.shape[1]
    root = conditional_node(logits)
    macs = 0

    def take(preset=None):
        nonlocal macs
        r = root.draw(rng) if preset is None else preset[0]
        if r not in root.children:
            q = model.first(p + model.role.weight[r]).tanh()
            first = conditional_node(model.pointer(q, k, m))
            first.query = q
            root.children[r] = first
            macs += pointer_macs(n)
        first = root.children[r]
        a = first.draw(rng) if preset is None else preset[1]
        b = -1
        if sizes[r] == 2:
            if a not in first.children:
                q = model.next(torch.cat((first.query, h[:, a]), 1)).tanh()
                first.children[a] = conditional_node(model.pointer(q, k, m))
                macs += pointer_macs(n, True)
            second = first.children[a]
            b = second.draw(rng) if preset is None else preset[2]
            second.update(b)
        first.update(a)
        root.update(r)
        return (r, a, b)

    for item in prior:
        take(item)
    extra = []
    while len(prior) + len(extra) < count and root.mass.any():
        extra.append(take())
    return extra, macs


@torch.inference_mode()
def issue(model, frame, sizes, depth, policy, condition, paid, seed):
    rows, refs = encode(frame)
    n = len(rows)
    if len(set(refs)) != n:
        raise ValueError("public row is not a unique named reference")
    memory = model.memory(tensor_rows([rows]), depth)
    h, k, m, p, logits = memory
    rng = torch.Generator().manual_seed(seed)
    cost = encoder_macs(n, depth, len(sizes))
    c1, c2 = pointer_macs(n), pointer_macs(n, True)
    # Common per-window compute allowance across depths. Rule samples need no further
    # decoder matmul. Realized arity determines the affordable number of pointer calls.
    cap = encoder_macs(n, 8, len(sizes)) + paid * c1
    limit = (cap - cost) // c1 if condition == "compute" else paid
    r = torch.multinomial(logits[0].softmax(0), limit, True, generator=rng)
    arity = torch.as_tensor(sizes)[r]
    if condition == "compute":
        affordable = (c1 + c2 * (arity == 2).long()).cumsum(0) <= cap - cost
        r = r[affordable]
        arity = arity[affordable]
    q = model.first(p + model.role(r)).tanh()
    a = torch.multinomial(model.pointer(q, k, m).softmax(1), 1, generator=rng).flatten()
    b = torch.full_like(a, -1)
    active = arity == 2
    if active.any():
        q2 = model.next(torch.cat((q[active], h[0, a[active]]), 1)).tanh()
        b[active] = torch.multinomial(
            model.pointer(q2, k, m).softmax(1), 1, generator=rng
        ).flatten()
    cost += len(r) * c1 + int(active.sum()) * c2
    draws = list(zip(r.tolist(), a.tolist(), b.tolist()))
    items = draws
    if policy == "wor":
        # Physical indices map bijectively to (token,op,version). All exclusion
        # state belongs to this single pre-submit frame and dies on return.
        items = list(dict.fromkeys(draws))
        if condition not in ("compute", "draw32", "draw32wall") and len(items) < paid:
            extra, work = finish_without_replacement(
                model, memory, sizes, items, paid, np.random.default_rng(seed)
            )
            items.extend(extra)
            cost += work
    req = []
    for i, (rule, first, second) in enumerate(items):
        parents = []
        for j in (first,) if second == -1 else (first, second):
            owner, op, version = refs[j]
            parents.append(dict(address=dict(token=owner, op=op), version=version))
        req.append(dict(rule=rule, run=frame["run"], token=i + 1, parents=parents))
    return req, dict(
        macs=cost,
        cap=cap,
        draws=len(draws),
        distinct=len(set(items)),
        paid=len(req),
        n=n,
    )
