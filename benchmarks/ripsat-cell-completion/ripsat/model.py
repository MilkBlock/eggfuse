"""Transformer, complete-Cell dynamic pointer and draft-conditioned readout."""

import torch
from torch import nn
from torch.nn import functional as F


class Pointer(nn.Module):
    def __init__(self, tables, rules, *, width=32, layers=1, heads=4):
        super().__init__()
        field_width = width // 4
        self.table = nn.Embedding(tables + 1, width, padding_idx=0)
        self.field = nn.Embedding(512, field_width, padding_idx=0)
        self.embed = nn.Linear(width + 3 * field_width, width)

        def block():
            return nn.TransformerEncoderLayer(
                width, heads, 2 * width, dropout=0, batch_first=True
            )

        self.encoder = block()
        if layers > 1:
            self.encoder = nn.TransformerEncoder(
                self.encoder, layers, enable_nested_tensor=False
            )
            for i in range(1, layers):
                self.encoder.layers[i] = block()
        self.choose = nn.Linear(width, rules)
        self.role = nn.Embedding(rules, width)
        self.first = nn.Linear(width, width)
        self.next = nn.Linear(2 * width, width)
        self.key = nn.Linear(width, width)

    def memory(self, x, depth=1):
        valid = x[:, :, 0] != 0
        h = self.embed(
            torch.cat((self.table(x[:, :, 0]), self.field(x[:, :, 1:]).flatten(2)), 2)
        )
        for _ in range(depth):
            h = self.encoder(h, src_key_padding_mask=~valid)
        pool = (h * valid[:, :, None]).sum(1) / valid.sum(1, keepdim=True)
        return h, self.key(h), valid, pool, self.choose(pool)

    def pointer(self, context, keys, valid):
        return (
            (keys * context[:, None])
            .sum(-1)
            .div(context.size(-1) ** 0.5)
            .masked_fill(~valid, -torch.inf)
        )

    def loss(self, batch, depth=1):
        rows, labels = zip(*batch)
        x = tensor_rows(rows)
        h, k, m, p, logits = self.memory(x, depth)
        labels = torch.tensor([(i, *l) for i, ls in enumerate(labels) for l in ls])
        i, r, a, b = labels.T
        q = self.first(p[i] + self.role(r)).tanh()
        value = F.cross_entropy(logits[i], r, reduction="sum")
        value = value + F.cross_entropy(self.pointer(q, k[i], m[i]), a, reduction="sum")
        active = b >= 0
        q2 = self.next(torch.cat((q[active], h[i[active], a[active]]), 1)).tanh()
        value = value + F.cross_entropy(
            self.pointer(q2, k[i[active]], m[i[active]]), b[active], reduction="sum"
        )
        return value / len(i), len(i)


def tensor_rows(rows):
    n = max(map(len, rows))
    return torch.tensor([r + [[0] * 4] * (n - len(r)) for r in rows])


class SubsetPointer(Pointer):
    def read_draft(self, memory, histories):
        """Write a full generated token's neural representation to its own parent slots.

        The caller supplies ordered references from the actual draft, never a list
        of valid partners. Nothing is removed from either pointer distribution.
        """
        entries = [(i, *t) for i, history in enumerate(histories) for t in history]
        if not entries:
            return memory
        h, _, valid, _, _ = memory
        i, rule, a, b = torch.tensor(entries, device=h.device).T
        second = b >= 0
        first_repr = self.first(self.role(rule) + h[i, a]).tanh()
        other = h[i, b.clamp_min(0)] * second[:, None]
        token = self.next(torch.cat((first_repr, other), -1)).tanh()
        n = h.size(1)
        delta = torch.zeros_like(h).flatten(0, 1)
        delta = delta.index_add(0, i * n + a, token)
        delta = delta.index_add(0, i[second] * n + b[second], token[second])
        present = torch.zeros_like(valid[:, 0]).index_fill(0, i, True)
        revised = self.encoder(h + delta.view_as(h), src_key_padding_mask=~valid)
        h = torch.where(present[:, None, None], revised, h)
        pool = (h * valid[:, :, None]).sum(1) / valid.sum(1, keepdim=True)
        return h, self.key(h), valid, pool, self.choose(pool)

    def log_joint(self, memory, entries):
        h, k, valid, p, logits = memory
        i, r, a, b = entries.T
        q = self.first(p[i] + self.role(r)).tanh()
        result = (
            logits.log_softmax(-1)[i, r]
            + self.pointer(q, k[i], valid[i])
            .log_softmax(-1)
            .gather(1, a[:, None])
            .flatten()
        )
        two = b >= 0
        q2 = self.next(torch.cat((q[two], h[i[two], a[two]]), -1)).tanh()
        lp = (
            self.pointer(q2, k[i[two]], valid[i[two]])
            .log_softmax(-1)
            .gather(1, b[two, None])
            .flatten()
        )
        return result.index_add(0, torch.where(two)[0], lp)

    def objective(self, rows, histories, remaining, strength=0.0):
        if not all(remaining):
            raise ValueError("no positive completion target; no END inferred")
        mem = self.read_draft(self.memory(tensor_rows(rows)), histories)

        def mean_per_state(groups, repeat=False):
            entries = torch.tensor([(i, *t) for i, g in enumerate(groups) for t in g])
            if not entries.numel():
                return mem[-1].new_zeros(())
            lp = self.log_joint(mem, entries)
            loss = (
                -torch.log(-torch.expm1(lp.clamp(max=-torch.finfo(lp.dtype).eps)))
                if repeat
                else -lp
            )
            counts = torch.tensor([len(g) for g in groups])
            return (loss / counts[entries[:, 0]]).sum() / len(groups)

        ce = mean_per_state(remaining)
        ul = mean_per_state(histories, True) if strength else ce.new_zeros(())
        return ce + strength * ul, ce


class CalculusPointer(SubsetPointer):
    def __init__(self, tables, rules, use_end, **dimensions):
        super().__init__(tables, rules, **dimensions)
        self.use_end = use_end
        if use_end:
            self.choose = nn.Linear(self.choose.in_features, rules + 1)

    def forward(self, rows, histories=None):
        """Encode padded public rows and optionally attend to pending full Cell tokens."""
        mem = self.memory(rows)
        return self.read_draft(mem, histories) if histories is not None else mem

    def completion_loss(self, xs, histories, labels, terminal):
        device = self.table.weight.device
        mem = self(tensor_rows(xs).to(device), histories)
        logits = mem[-1]
        if self.use_end:
            # A pending draft must be submitted and published before a global END.
            busy = torch.tensor([bool(h) for h in histories], device=device)
            logits = torch.cat(
                [logits[:, :-1], logits[:, -1:].masked_fill(busy[:, None], -torch.inf)],
                1,
            )
            mem = (*mem[:-1], logits)
        entries = [(i, *v) for i, y in enumerate(labels) for v in y]
        counts = torch.tensor([len(y) for y in labels], device=device)
        stops = torch.tensor(terminal, dtype=torch.bool, device=device)
        if any(flag and h for flag, h in zip(terminal, histories, strict=True)):
            raise ValueError("cannot end a view with pending requests")
        if not torch.equal(stops, counts == 0) or (stops.any() and not self.use_end):
            raise ValueError("unknown or unsupported label")
        loss = logits.new_zeros(())
        if entries:
            ix = torch.tensor(entries, device=device)
            loss = -(self.log_joint(mem, ix) / counts[ix[:, 0]]).sum()
        if stops.any():
            loss = loss - logits[stops].log_softmax(-1)[:, -1].sum()
        return loss / len(xs)
