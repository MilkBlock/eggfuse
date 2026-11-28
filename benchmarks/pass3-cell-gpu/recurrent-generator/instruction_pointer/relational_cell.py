"""Recipe graph conditioned Cell completion on public observations, with batched dynamic pointers."""

import math

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F
from torch.nn.utils.rnn import pad_sequence

from catalog import symbol
from semantic_catalog import SemanticCatalog


def longs(x):
    return torch.as_tensor(x, dtype=torch.long)


def bits(x):
    v = np.asarray(x, dtype=np.uint64)
    return torch.from_numpy(
        ((v[..., None] >> np.arange(64, dtype=np.uint64)) & 1).astype(np.float32) * 2
        - 1
    )


class RecipeGraph:
    def __init__(self, prog, layouts, roles):
        cat = SemanticCatalog(prog)
        self.layouts, self.roles = layouts, roles
        self.links = cat.field_links
        factors = [list(v) for v in cat.factors]
        # The existing compiler supplies typed operands, constants and named table identities.
        for i, name in cat.names:
            factors[i].append(("name", name))
        for i, literal in cat.constants:
            factors[i].append(("literal", literal))
        edges = list(cat.edges)
        self.root_rules = [layout[0][0] for layout in layouts]
        template_nodes = []
        for body in layouts:
            if len(body) == 1:
                template_nodes.append(cat.roots["generated", body[0][0]])
                continue
            root = len(factors)
            factors.append(["higher"])
            step_ids = []
            for j, (rid, _, wires) in enumerate(body):
                node = len(factors)
                factors.append(["step", ("ordinal", j)])
                edges += [(cat.roots["generated", rid], node, 32), (node, root, 33)]
                for slot, (pred, port) in enumerate(wires):
                    if pred >= 0:
                        src = step_ids[pred]
                        # Preserve which producer output feeds which consumer operand.
                        wire = len(factors)
                        factors.append(["wire", ("out", port), ("in", slot)])
                        edges.extend(
                            [(src, wire, 34), (wire, node, 35), (wire, root, 36)]
                        )
                step_ids.append(node)
            template_nodes.append(root)
        ii, ff = zip(
            *[(i, symbol(f) % 1024) for i, fs in enumerate(factors) for f in fs]
        )
        self.node_count = len(factors)
        self.labels, self.indices = longs(ff), longs(ii)
        self.edges = longs(edges).reshape(-1, 3).T.contiguous()
        self.degree = (
            torch.bincount(self.edges[1], minlength=len(factors))
            .clamp_min(1)
            .sqrt()[:, None]
        )
        self.templates = longs(template_nodes)
        self.tables = longs([cat.roots["initial", i] for i in range(len(cat.tables))])
        self.role_nodes = [cat.inputs["generated", rid] for rid in self.root_rules]


class Reader(nn.Module):
    def __init__(self, d):
        super().__init__()
        self.attention = nn.MultiheadAttention(d, 4, batch_first=True)
        self.pre = nn.LayerNorm(d)
        self.ff = nn.Sequential(
            nn.LayerNorm(d), nn.Linear(d, 4 * d), nn.GELU(), nn.Linear(4 * d, d)
        )

    def forward(self, q, memory, pad):
        x = (
            q
            + self.attention(
                self.pre(q), memory, memory, key_padding_mask=pad, need_weights=False
            )[0]
        )
        return x + self.ff(x)


class RelationalCell(nn.Module):
    def __init__(self, width=64, depth=2):
        super().__init__()
        self.d = width
        self.symbol = nn.Embedding(1024, width)
        self.edge = nn.Embedding(128, width)
        self.message = nn.Linear(width, width)
        self.graph_norm = nn.LayerNorm(width)
        self.field = nn.Linear(64, width)
        self.numeric = nn.Linear(8, width)
        self.kind = nn.Embedding(5, width)
        self.status = nn.Linear(64, width)
        self.state = nn.Linear(4, width)
        self.query = nn.Linear(width, width)
        self.key = nn.Linear(width, width)
        self.value = nn.Linear(width, width)
        self.readers = nn.ModuleList(Reader(width) for _ in range(depth))
        self.relation_gain = nn.Parameter(torch.ones(()))
        self.graph_cache = {}
        self.online_graph = None

    def train(self, mode=True):
        self.graph_cache.clear()
        return super().train(mode)

    def graph(self, g):
        if not self.training and not torch.is_grad_enabled() and g in self.graph_cache:
            return self.graph_cache[g]
        h = self.symbol.weight.new_zeros((g.node_count, self.d)).index_add(
            0, g.indices, self.symbol(g.labels)
        )
        src, dst, role = g.edges
        for _ in range(2):
            msg = self.message(h)[src] * (1 + self.edge(role.remainder(128)).tanh())
            h = self.graph_norm(
                h + torch.zeros_like(h).index_add(0, dst, msg) / g.degree
            )
        if not self.training and not torch.is_grad_enabled():
            self.graph_cache[g] = h
        return h

    def position(self, indices):
        # Unbounded ordinal signal, including physical port and operand indices.
        e = torch.arange(0, self.d, 2) * (-math.log(10000) / self.d)
        a = indices[..., None] * e.exp()
        return torch.stack([a.sin(), a.cos()], -1).flatten(-2)

    def observation(self, g, s, h):
        ports = s["ports"]
        p = len(ports)
        types = longs([r[3] for r in ports])
        addresses = [r[0] for r in ports]
        lookup = {r: i for i, r in enumerate(addresses)}
        owners = {}
        group = longs([owners.setdefault(r[1], len(owners)) for r in ports])
        f = max([1] + [len(r[4]) for r in ports])
        data = np.zeros((p, f), np.uint64)
        for i, r in enumerate(ports):
            data[i, : len(r[4])] = r[4]
        fields = self.field(bits(data))
        valid = torch.arange(f) < longs([len(r[4]) for r in ports])[:, None]
        field_rows = (
            (fields + self.position(torch.arange(f))).tanh() * valid[:, :, None]
        ).sum(1) / valid.sum(1, keepdim=True).clamp_min(1)
        codes = h[g.templates]

        def named(tids):
            return F.pad(codes, (0, 0, 0, 1))[
                longs([t if t >= 0 else len(codes) for t in tids])
            ]

        def numeric(rows):
            return self.numeric(
                torch.as_tensor(rows, dtype=torch.float32).reshape(-1, 8).asinh()
            )

        rows = (
            field_rows
            + h[g.tables[types]]
            + named([r[2] for r in ports])
            + self.kind.weight[1]
        )
        rows = rows + numeric(
            [
                [
                    r[0][1],
                    r[0][2],
                    s["epoch"] - r[0][2],
                    int(r[5]),
                    len(r[4]),
                    len(r[6]),
                    0,
                    0,
                ]
                for r in ports
            ]
        )

        def references(base, parents):
            destinations = []
            sources = []
            positions = []
            for i, refs in enumerate(parents):
                for j, ref in enumerate(refs):
                    destinations.append(i)
                    sources.append(lookup.get(tuple(ref), p))
                    positions.append((j, ref[1], ref[2]))
            if not sources:
                return base
            # Missing/retired names remain non-addressable. Keep declared ref metadata.
            meta = self.position(longs([v[0] for v in positions])) + numeric(
                [
                    [op, version, 0, 0, 0, 0, 0, int(src == p)]
                    for (_, op, version), src in zip(positions, sources)
                ]
            )
            payload = F.pad(rows, (0, 0, 0, 1))[longs(sources)] + meta
            return base.index_add(0, longs(destinations), payload.tanh())

        port = references(rows, [r[6] for r in ports])
        owner = rows.new_zeros((len(owners), self.d)).index_add(0, group, port)
        owner = (
            owner / torch.bincount(group, minlength=len(owners)).clamp_min(1)[:, None]
            + self.kind.weight[2]
        )
        port = port + owner[group]
        records = s.get("request_receipts", ())
        receipts = named([r[2] for r in records]) + self.kind.weight[3]
        receipts = receipts + numeric(
            [
                [
                    run,
                    epoch,
                    s["epoch"] - epoch,
                    reply[1],
                    reply[2],
                    reply[3],
                    len(refs),
                    0,
                ]
                for run, epoch, t, refs, reply in records
            ]
        )
        receipts = references(receipts, [r[3] for r in records])
        # Preserve full signed receipt word as a value (no lookup by its numeric magnitude).
        receipts = receipts + self.status(
            bits(np.array([int(r[4][3]) % (1 << 64) for r in records], dtype=np.uint64))
        )
        root = (
            numeric(
                [
                    [
                        s["run"],
                        s["epoch"],
                        *s["response"],
                        len(records),
                        int(s.get("check_dirty", False)),
                        0,
                    ]
                ]
            )
            + self.kind.weight[0]
        )
        memory = torch.cat([root, owner, port, receipts])
        present = set(types.tolist())
        menu = [
            t for t in s["menu"] if all(r in present for r in g.roles[g.root_rules[t]])
        ]
        flags = s.get("rule_state", {})

        def rule(t):
            rid = g.root_rules[t]
            wm, dirty = flags.get(rid, (0, False))
            return [
                math.log1p(wm),
                float(dirty),
                float(rid in flags),
                float(s.get("check_dirty", False)),
            ]

        templates = codes[longs(menu)] + self.state(
            torch.tensor([rule(t) for t in menu]).reshape(-1, 4).float()
        )
        return (
            root[0],
            memory,
            templates,
            menu,
            port,
            types,
            F.normalize(fields, dim=-1),
            lookup,
        )

    def complete(self, items, targets=None, rng=None, slots=0):
        """Simultaneously decode states and all their supplied target paths; never enumerate tuples."""
        graphs = {}
        obs = []
        for g, s in items:
            if g not in graphs:
                graphs[g] = self.graph(g)
            obs.append(self.observation(g, s, graphs[g]))
        root, memory, templates, menus, ports, types, fields, lookups = zip(*obs)

        def pad(vals, padding_value=0):
            return pad_sequence(vals, batch_first=True, padding_value=padding_value)

        def mask(vals):
            return (
                torch.arange(max(map(len, vals)))[None, :]
                >= longs(list(map(len, vals)))[:, None]
            )

        def reader(q):
            for layer in self.readers:
                q = layer(q, mem, mpad)
            return self.query(q)

        def choose(lp, target):
            if target is not None:
                return target
            probs = lp.detach().double().exp().numpy()
            return longs(
                [
                    rng.choice(len(x), p=x / x.sum())
                    for x in probs.reshape(-1, probs.shape[-1])
                ]
            ).reshape(lp.shape[:-1])

        if any(not m for m in menus):
            if len(items) == 1 and targets is None:
                return []
            raise ValueError("verified target outside static construction space")
        mem, mpad = pad(memory), mask(memory)
        codes = pad(templates)
        q = reader(torch.stack(root)[:, None])
        logits = (q @ codes.transpose(1, 2)) / math.sqrt(self.d)
        tlp = logits[:, 0].masked_fill(mask(templates), -torch.inf).log_softmax(-1)
        b = len(items)
        n = max(map(len, targets)) if targets is not None else slots
        batch = torch.arange(b)[:, None]
        if targets is not None:
            named_targets = [list(t) + [t[0]] * (n - len(t)) for t in targets]
            target_ids = longs(
                [
                    [menu.index(t) for t, _ in ts]
                    for menu, ts in zip(menus, named_targets)
                ]
            )
        else:
            target_ids = None
        ti = choose(tlp[:, None].expand(-1, n, -1), target_ids)
        score = tlp[batch, ti]
        tids = [[menus[i][t] for t in ts] for i, ts in enumerate(ti.tolist())]
        roles = [
            [g.roles[g.root_rules[t]] for t in ts] for (g, _), ts in zip(items, tids)
        ]
        hidden = q + codes[batch, ti]
        arity = longs([[len(r) for r in row] for row in roles])
        keys = self.key(pad(ports))
        values = self.value(pad(ports))
        p = keys.size(1)
        ty = pad(types, -1)
        chosen = []
        for j in range(int(arity.max())):
            active = arity > j
            wanted = longs([[r[j] if len(r) > j else -1 for r in row] for row in roles])
            role = torch.stack(
                [
                    graphs[g][
                        longs(
                            [
                                g.role_nodes[t][j] if j < len(g.role_nodes[t]) else 0
                                for t in row
                            ]
                        )
                    ]
                    for (g, _), row in zip(items, tids)
                ]
            )
            q = reader(hidden + role)
            logits = (q @ keys.transpose(1, 2)) / math.sqrt(self.d)
            # The CPU handles only static operand wiring. Each selected row
            # is compared to the whole public candidate field tensor on device.
            rel = []
            for i, ((g, _), ts, f) in enumerate(zip(items, tids, fields)):
                delta = logits.new_zeros((n, p))
                for t in set(ts):
                    pos = [l for l, tid in enumerate(ts) if tid == t]
                    rid = g.root_rules[t]
                    for k, prev in enumerate(chosen):
                        for u, v in g.links.get((rid, k, j), ()):
                            if max(u, v) >= f.size(1):
                                continue
                            ix = longs(pos)
                            sims = f[prev[i, ix], u] @ f[:, v].T
                            delta = delta.index_add(0, ix, F.pad(sims, (0, p - len(f))))
                rel.append(delta)
            logits = logits + self.relation_gain * math.sqrt(self.d) * torch.stack(rel)
            lp = logits.masked_fill(
                active[:, :, None] & (ty[:, None, :] != wanted[:, :, None]), -torch.inf
            ).log_softmax(-1)
            gold = (
                None
                if targets is None
                else longs(
                    [
                        [lookups[i][refs[j]] if j < len(refs) else 0 for _, refs in ts]
                        for i, ts in enumerate(named_targets)
                    ]
                )
            )
            pi = choose(lp, gold)
            score = score + torch.where(
                active, lp.gather(-1, pi[:, :, None]).squeeze(-1), 0
            )
            hidden = q + values[batch, pi] + role
            chosen.append(pi)
        if targets is not None:
            return [x[: len(ts)] for x, ts in zip(score, targets)]
        return [
            (
                t,
                tuple(
                    items[0][1]["ports"][v[0, i]][0] for v in chosen[: len(roles[0][i])]
                ),
            )
            for i, t in enumerate(tids[0])
        ]

    def prepare(self, w):
        if self.online_graph is None or self.online_graph[0] is not w:
            self.graph_cache.clear()
            self.online_graph = (w, RecipeGraph(w.prog, w.layouts, w.roles))

    def generate(self, w, s, rng, slots):
        self.prepare(w)
        return self.complete([(self.online_graph[1], s)], rng=rng, slots=slots)
