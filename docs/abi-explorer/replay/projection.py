"""Project one signed invocation onto the ABI Doc token-sequence wire format."""

import json


def render_rows(values, tables, goal=False):
    rows = []
    for i, item in enumerate(values):
        if goal:
            key = "Δ" + str(i + 1)
            table, fields = item
        else:
            key, table, fields = item
        name, kind, schema = tables[table]
        result = len(schema) - 1 if kind in ("constructor", "function") else -1
        links = [
            ["结果" if int(pos) == result else "参数" + pos, "E" + str(value)]
            for pos, value in sorted(fields.items(), key=lambda x: int(x[0]))
        ]
        rows.append(
            {
                "id": key,
                "label": name,
                "table": table,
                "links": links,
                "sort": schema[-1] if result >= 0 else kind,
                "goal": goal,
                "omitted": len(schema) - len(fields),
            }
        )
    return rows


def project(uid, dataset, source, ports, tables, choices):
    """Use only visible aliases. Keep archived targets separate from the public frame."""
    rows = render_rows(ports, tables)
    refs = source["refs"]
    if not set(refs).issubset(row["id"] for row in rows):
        raise ValueError("missing versioned port")
    delta = render_rows(source["goal"], tables, goal=True)
    s = {k: v for k, v in source.items() if k != "goal"}
    # Preserve row order and aliases. This metadata is never an input to the graph or sampler.
    s["goalProjection"] = json.dumps(source["goal"], sort_keys=True, separators=(",", ":"))
    tokens = []
    for i, (op, value) in enumerate(s["prefix"]):
        # Instances are signed owners. Never infer an alias for a missing output.
        operands = (
            [r["id"] for r in rows if r["id"].startswith("(" + str(value) + ",")] if op == "cell" else []
        )
        tokens.append(
            {"kind": op, "text": op + " " + str(value), "refs": operands, "size": s["sizes"][i]}
        )
    tokens.append(
        {
            "kind": "recipe",
            "text": "recipe " + str(s["recipe"]),
            "refs": [],
            "size": s["sizes"][len(tokens)],
        }
    )
    for i, ref in enumerate(refs):
        options = choices[i]
        tokens.append(
            {
                "kind": "ref",
                "text": ref,
                "refs": [ref],
                "slot": i + 1,
                "size": s["sizes"][len(tokens)],
                "options": [
                    {"ref": opt, "count": len(us), "id": uid if opt == ref else us[0]}
                    for opt, us in sorted(options.items())
                ],
            }
        )
    tokens.append({"kind": "control", "text": "APPLY", "refs": []})
    tokens.append({"kind": "goal", "text": "目标 Δ", "refs": [r["id"] for r in delta]})
    return {
        "id": uid,
        "dataset": dataset,
        "source": s,
        "title": s["family"],
        "frames": [{"title": "公开起点", "rows": rows}, {"title": "目标投影", "rows": delta}],
        "groups": [{"title": "Run " + str(s["run"]), "frame": 0, "tokens": tokens}],
    }
