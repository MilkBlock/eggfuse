"""Offline native donor slicing and exact canonical forms for boundary-labelled e-graphs."""

import json
import zlib
from collections import defaultdict

import igraph

OPS = "Add Mul Sub Div Pow Integral Diff Cos Sin Sqrt Ln Const Var RipenInput".split()


def native_rows(graph):
    nodes = graph["nodes"]
    rows = []
    for v in nodes.values():
        op = v["op"]
        if op not in OPS or v.get("subsumed"):
            continue
        args = [nodes[k] for k in v["children"]]
        args = tuple(
            json.loads(x["op"]) if op in ("Var", "Const", "RipenInput") else x["eclass"]
            for x in args
        )
        rows.append((op, args, v["eclass"]))
    return rows


def runtime_rows(rows):
    def read(v):
        return v["eq"] if "eq" in v else v["value"]

    return [
        (r["table"], tuple(map(read, r["values"][:-1])), read(r["values"][-1]))
        for r in rows
        if not r["subsumed"]
    ]


def canonical(rows, *, pin_boundaries=False):
    # BLISS individualization/refinement. Serialize the actual canonical labelled
    # graph: hashes alone and a WL histogram cannot establish isomorphism.
    labels, edges, classes = [], [], {}

    def vertex(label):
        labels.append(label)
        return len(labels) - 1

    def cls(c):
        if c not in classes:
            classes[c] = vertex("Math")
        return classes[c]

    bounds = {}
    for op, args, result in rows:
        en = vertex("op/" + op)
        edges.append((en, cls(result)))
        for j, v in enumerate(args):
            port = vertex("arg/" + str(j))
            if op == "RipenInput":
                if v not in bounds:
                    bounds[v] = vertex(
                        f"boundary/i64/{v}" if pin_boundaries else "boundary/i64"
                    )
                child = bounds[v]
            elif op in ("Const", "Var"):
                child = vertex("literal/" + json.dumps(v))
            else:
                child = cls(v)
            edges.extend(((en, port), (port, child)))
    colors = {v: i for i, v in enumerate(sorted(set(labels)))}
    g = igraph.Graph(n=len(labels), edges=edges, directed=True)
    g.vs["color"] = [colors[x] for x in labels]
    perm = g.canonical_permutation(color=g.vs["color"])
    cg = g.permute_vertices(perm)
    key = sorted(colors), cg.vs["color"], sorted(cg.get_edgelist())
    return zlib.compress(json.dumps(key, separators=(",", ":")).encode(), 1)


class Donor:
    def __init__(self, graph):
        self.rows = native_rows(graph)
        self.byclass = defaultdict(list)
        for i, (op, args, r) in enumerate(self.rows):
            for c in {r, *(args if op not in ("Const", "Var", "RipenInput") else ())}:
                self.byclass[c].append(i)

    def slice(self, rng):
        n = rng.randint(5, 17)
        picked = {rng.randrange(len(self.rows))}

        def classes(i):
            op, args, r = self.rows[i]
            return [r] if op in ("Const", "Var") else [r, *args]

        touched = classes(next(iter(picked)))
        for _ in range(n * 4):
            j = rng.choice(self.byclass[rng.choice(touched)])
            if j not in picked:
                picked.add(j)
                touched.extend(classes(j))
            if len(picked) >= n:
                break
        return self.materialize(picked)

    def materialize(self, picked):
        """Reconstruct the exact saved entry and its original native row order."""
        part = [self.rows[i] for i in sorted(picked)]
        inputs = {c for op, args, r in part if op not in ("Const", "Var") for c in args}
        cuts = sorted(inputs - {r for _, _, r in part})
        if len(part) + len(cuts) > 20:
            return None
        part.extend(("RipenInput", (j,), c) for j, c in enumerate(cuts))
        # Require a finite ground representative for every selected native class.
        terms = {}

        def term(op, args):
            vs = [
                json.dumps(v) if op in ("Const", "Var", "RipenInput") else terms[v]
                for v in args
            ]
            return "(" + " ".join([op, *vs]) + ")"

        for _ in range(len(part)):
            progress = False
            for op, args, r in part:
                if r not in terms and (
                    op in ("Const", "Var", "RipenInput")
                    or all(c in terms for c in args)
                ):
                    terms[r] = term(op, args)
                    progress = True
            if not progress:
                break
        if len(terms) != len({r for _, _, r in part}):
            return None
        initial, commands = [], []

        def ref(c):
            return {"eq": f"Value({class_index[c]})", "sort": "Math"}

        class_index = {c: i for i, c in enumerate(terms)}
        for op, args, r in part:
            name = term(op, args)
            cmd = name if name == terms[r] else f"(union {terms[r]} {name})"
            commands.append(cmd)
            vs = [
                (
                    {"value": v, "sort": "String" if op == "Var" else "i64"}
                    if op in ("Const", "Var", "RipenInput")
                    else ref(v)
                )
                for v in args
            ]
            initial.append(dict(table=op, values=[*vs, ref(r)], subsumed=False))
        return initial, "\n".join(commands), sorted(picked)


def depth(result):
    # With changing class identity, the simple named-parent chain can omit an
    # equality/enabling dependency. Do not silently give such cases depth one.
    gains = dict(result["credit"]["origins"])
    if not any(gains.values()):
        return 0
    if result["credit"]["signed_external"][2] or any(
        p["version"] != 0 and p["address"]["token"] < 0
        for t in result["requests"]
        for p in t["parents"]
    ):
        return None
    if any(r["forwarded"] for f in result["frames"] for _, r in f["updates"]):
        return None
    chains, produced = {}, {}
    for f in result["frames"]:
        for a, row in f["updates"]:
            k = (a["token"], a["op"])
            if k in produced and produced[k] != row["version"]:
                return None
            produced[k] = row["version"]
    for t in result["requests"]:
        ds = []
        for p in t["parents"]:
            owner = p["address"]["token"]
            if owner >= 0 and owner not in chains:
                return None
            ds.append(chains.get(owner, 0))
        chains[t["token"]] = 1 + max(ds, default=0)
    return max(chains[k] for k, v in gains.items() if v)
