"""Standalone, offline graph and request comparison in the reference e-class namespace."""

import gzip
import json
import shutil
import subprocess
from html import escape
from itertools import islice
from pathlib import Path

from .graphs import canonical, matched_rows, runtime_rows


def read_comparison(evaluation, index=0):
    if index < 0:
        raise ValueError("index must be nonnegative")
    with gzip.open(Path(evaluation) / "comparisons.jsonl.gz", "rt") as src:
        row = next(islice(src, index, None), None)
    if row is None:
        raise IndexError(f"No comparison at index {index}")
    return json.loads(row)


def _diagram(rows):
    """Draw native e-classes with their member expressions and ordered dependencies."""
    if not shutil.which("dot"):
        return ""
    from collections import defaultdict

    groups = defaultdict(list)
    for op, args, cls in runtime_rows(rows):
        groups[cls].append((op, args))
    classes = {c: i for i, c in enumerate(groups)}
    dot = [
        'digraph G {rankdir=LR; graph [bgcolor="transparent"]; node [fontname="Helvetica",fontsize=10];'
    ]
    for cls, members in groups.items():
        i = classes[cls]
        dot.append(
            f'subgraph cluster_{i} {{ label={json.dumps(str(cls))}; color="#b9c8d4";'
        )
        for j, (op, args) in enumerate(members):
            literal = op in ("RipenInput", "Const", "Var")
            name = op + (" " + str(args[0]) if literal and args else "")
            dot.append(f"n{i}_{j} [label={json.dumps(name)}, shape=box];")
        dot.append("}")
    for cls, members in groups.items():
        for j, (op, args) in enumerate(members):
            if op not in ("RipenInput", "Const", "Var"):
                for k, arg in enumerate(args):
                    dot.append(
                        f'n{classes[cls]}_{j} -> n{classes[arg]}_0 [label="{k}",fontsize=8];'
                    )
    svg = subprocess.run(
        ["dot", "-Tsvg"],
        input="\n".join(dot + ["}"]),
        text=True,
        capture_output=True,
        check=True,
    ).stdout
    return (
        '<details><summary>查看 e-graph 接线图</summary><div class="diagram">'
        + svg[svg.index("<svg") :].strip()
        + "</div></details>"
    )


def visualize(world, completion, output):
    """Render the initial graph, verified closure, model progress and exact signed tape."""
    reference = runtime_rows(world["final"])
    initial = runtime_rows(world["initial"])
    if completion["windows"] and canonical(
        runtime_rows(completion["windows"][0]["before"]), pin_boundaries=True
    ) != canonical(initial, pin_boundaries=True):
        raise ValueError("Completion was generated from a different initial graph")

    def ordered(rows):
        return sorted(
            matched_rows(runtime_rows(rows), reference),
            key=lambda x: (str(x[1]), x[0][0], repr(x[0][1])),
        )

    def formatted(row):
        (op, args), cls = row
        return f"{cls} ← {op}({', '.join(map(str, args))})"

    base = set(ordered(world["initial"]))
    targets = ordered(world["final"])
    windows = completion["windows"]
    states = [w["before"] for w in windows] + [completion["final"]]
    gains = dict(completion["credit"]["origins"])

    def table(rows, missing=frozenset()):
        return (
            "<ul>"
            + "".join(
                '<li class="'
                + ("missing" if r in missing else "base" if r in base else "new")
                + '">'
                + escape(formatted(r))
                + "</li>"
                for r in rows
            )
            + "</ul>"
        )

    def raw_graph(rows):
        return (
            "<details><summary>本图原生 e-class 与字段</summary><pre>"
            + escape(json.dumps(runtime_rows(rows), ensure_ascii=False, indent=1))
            + "</pre></details>"
        )

    panels = []
    reference_diagram = _diagram(world["final"])
    for i, state in enumerate(states):
        actual = ordered(state)
        missing = set(targets) - set(actual)
        current = windows[i] if i < len(windows) else None
        if current:
            run = current["run"]
            requests = [t for t in completion["tape"] if t["run"] == run]
            caption = f"Run {run} · 发布后，签发前"
            trace = (
                "END"
                if current["end"]
                else f"{len(current['raw'])} 提案，{len(requests)} 枚付费请求"
            )
        else:
            requests = []
            caption = "执行终图"
            trace = f"{completion['reason']} · 共 {len(completion['tape'])} 枚付费请求"
        tokens = [
            f"#{t['token']}  rule {t['rule']}  ("
            + ", ".join(
                f"{p['address']['token']}.{p['address']['op']}@v{p['version']}"
                for p in t["parents"]
            )
            + f")  · 有效操作 {gains.get(t['token'], 0)}"
            for t in requests
        ]
        panels.append(
            f'<section class="step" {"hidden" if i + 1 < len(states) else ""}><h2>{caption}</h2><p>{escape(trace)}</p><pre>{escape(chr(10).join(tokens))}</pre><div class="cols"><article><h3>原生参考终图 · {len(targets)} 行</h3>{table(targets, missing)}{reference_diagram}</article><article><h3>模型已产生 · {len(actual)} 行</h3>{table(actual)}{_diagram(state)}{raw_graph(state)}</article></div></section>'
        )
    exact = canonical(reference, pin_boundaries=True) == canonical(
        runtime_rows(completion["final"]), pin_boundaries=True
    )
    original = f"<details><summary>原始输入 · {len(base)} 行</summary><pre>{escape(world.get('entry', ''))}</pre>{table(sorted(base, key=repr))}{_diagram(world['initial'])}{raw_graph(world['initial'])}</details>"
    reference_raw = (
        "<details><summary>Teacher 原始终图及具名请求</summary>"
        + raw_graph(world["final"])
    )
    if "teacher_requests" in world:
        reference_raw += (
            "<pre>"
            + escape(
                json.dumps(world["teacher_requests"], ensure_ascii=False, indent=1)
            )
            + "</pre>"
        )
    reference_raw += "</details>"
    markup = Path(__file__).with_name("assets").joinpath("comparison.html").read_text()
    import string

    markup = string.Template(markup).substitute(
        uid=escape(world["uid"]),
        status="整图饱和" if exact else "尚未达到参考终图",
        original=original,
        reference=reference_raw,
        panels="".join(panels),
    )
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(markup, encoding="utf-8")
    return output.resolve()
