import numpy as np
import torch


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


def draw(model, mem, arities, count, gen):
    h, k, v, p, rlog = mem
    r = torch.multinomial(rlog[0].softmax(0), count, True, generator=gen)
    q = model.first(p + model.role(r)).tanh()
    a = torch.multinomial(
        model.pointer(q, k, v).softmax(-1), 1, generator=gen
    ).flatten()
    b = torch.full_like(a, -1)
    two = arities[r] == 2
    if two.any():
        q2 = model.next(torch.cat((q[two], h[0, a[two]]), -1)).tanh()
        b[two] = torch.multinomial(
            model.pointer(q2, k, v).softmax(-1), 1, generator=gen
        ).flatten()
    return list(zip(r.tolist(), a.tolist(), b.tolist()))
