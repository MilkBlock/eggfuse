import json
import zlib
from collections import Counter

import igraph

OPS = [
    "Add",
    "Mul",
    "Sub",
    "Div",
    "Pow",
    "Integral",
    "Diff",
    "Cos",
    "Sin",
    "Sqrt",
    "Ln",
    "Const",
    "Var",
    "RipenInput",
]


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


def matched_rows(rows, reference):
    """Map the generated ground e-classes into the reference quotient via constructors."""
    index = {(op, args): cls for op, args, cls in reference}
    mapping = {}
    ready = set()
    pending = list(rows)
    while pending:
        later = []
        for op, args, cls in pending:
            if op in ("RipenInput", "Const", "Var"):
                key = (op, args)
            elif all(c in mapping for c in args):
                key = (op, tuple(mapping[c] for c in args))
            else:
                later.append((op, args, cls))
                continue
            if key not in index:
                raise ValueError("native proposal outside reference closure")
            dest = index[key]
            if mapping.setdefault(cls, dest) != dest:
                raise ValueError("inconsistent generated equality")
            ready.add((key, dest))
        if len(later) == len(pending):
            raise ValueError("unsupported ungrounded class")
        pending = later
    return ready


def stats(c):
    def div(k, n):
        return c[k] / c[n] if c[n] else None

    return dict(
        saturation=div("exact", "worlds"),
        coverage=div("new_rows", "ref_new"),
        early_stop=div("early", "worlds"),
        early_among_end=div("early", "model_end"),
        explicit_true_end=div("right_end", "worlds"),
        post_sat_per_world=div("post_sat_paid", "worlds"),
        repeat_rate=div("repeats", "raw"),
        EPT=div("ops", "paid"),
        EPS=div("ops", "seconds"),
        avg_paid=div("paid", "worlds"),
        **c,
    )


def trajectory_counts(q, success, new_rows, ref_new, is_saturated):
    c = Counter(
        worlds=1,
        exact=success,
        new_rows=new_rows,
        ref_new=ref_new,
        model_end=0,
        source_schedule=0,
        paid_cap=0,
        productive=0,
        productive_later=0,
        productive_new_ref=0,
    )
    c[q["reason"]] += 1
    gains = dict(q["credit"]["origins"])
    c.update(
        paid=len(q["tape"]),
        ops=sum(gains.values()),
        seconds=q["seconds"],
        early=q["reason"] == "model_end" and not success,
        right_end=q["reason"] == "model_end" and success,
        source_incomplete=q["reason"] == "source_schedule" and not success,
        cap_incomplete=q["reason"] == "paid_cap" and not success,
        met_budget=len(q["tape"]) == q["budget"],
    )
    for t in q["tape"]:
        c["productive"] += gains.get(t["token"], 0) > 0
        c["productive_later"] += t["run"] > 1 and gains.get(t["token"], 0) > 0
        newref = any(
            p["address"]["token"] > 0 or p["version"] > 0 for p in t["parents"]
        )
        c["productive_new_ref"] += newref and gains.get(t["token"], 0) > 0
    for w in q["windows"]:
        sat = is_saturated(w["before"])
        c["pre_sat_windows"] += not sat
        c["sat_windows"] += sat
        c["post_sat_paid"] += sat * w["paid"]
        c["raw"] += len(w["raw"])
        c["repeats"] += len(w["raw"]) - len(set(map(tuple, w["raw"])))
    return c
