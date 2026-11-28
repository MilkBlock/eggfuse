"""Full-token set completion in one published view. Only draft incidences cross draws."""

import gzip
import json

import torch

from train_one_round import Pointer, encode, tensor_rows


def load_examples(path):
    data = []
    with gzip.open(path, "rt") as stream:
        for line in stream:
            row = json.loads(line)
            x, refs = encode(row["frame"])
            if len(set(refs)) != len(refs):
                raise ValueError("ambiguous public address")
            loc = {ref: i for i, ref in enumerate(refs)}
            labels = []
            for req in row["targets"]:
                parents = [
                    loc[p["address"]["token"], p["address"]["op"], p["version"]]
                    for p in req["parents"]
                ]
                a, b = parents if len(parents) == 2 else (parents[0], -1)
                labels.append((req["rule"], a, b))
            if len(set(labels)) != len(labels):
                raise ValueError("duplicate named teacher target")
            data.append((row["uid"], x, labels))
    return data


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
