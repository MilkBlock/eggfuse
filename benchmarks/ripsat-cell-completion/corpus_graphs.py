"""Offline native donor slicing and exact canonical forms for boundary-labelled e-graphs."""

from eggfuse.ripsat.graphs import (
    canonical as canonical,
    native_rows,
    runtime_rows as runtime_rows,
    depth as depth,
)

import json
from collections import defaultdict


OPS = "Add Mul Sub Div Pow Integral Diff Cos Sin Sqrt Ln Const Var RipenInput".split()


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
