"""Export native donor e-graphs for each original Math benchmark expression separately."""

import json
import subprocess
from pathlib import Path


def donors(source, out, rounds=8):
    text = source.read_text()
    start = text.index('\n(Integral (Ln (Var "x"))')
    rules = text[:start]
    commands = text[start : text.index("(run 11)")].strip()
    # These top-level forms are the original benchmark's seven ground expressions.
    expressions, current, depth = [], [], 0
    for line in commands.splitlines():
        current.append(line)
        depth += line.count("(") - line.count(")")
        if depth == 0:
            expressions.append("\n".join(current))
            current.clear()
    if len(expressions) != 7 or current:
        raise ValueError("unexpected MathMicrobenchmark source")
    out.mkdir(parents=True, exist_ok=True)
    for i, expression in enumerate(expressions):
        path = out / f"donor-{i}.egg"
        path.write_text(f"{rules}\n{expression}\n(run {rounds})\n")
        subprocess.run(
            [
                "egglog",
                "--to-json",
                "--max-functions",
                "64",
                "--max-calls-per-function",
                "2000000",
                str(path.resolve()),
            ],
            cwd=out,
            timeout=60,
            check=True,
        )
        graph = json.loads(path.with_suffix(".json").read_text())
        print(i, len(graph["nodes"]), flush=True)


if __name__ == "__main__":
    import sys

    donors(Path(sys.argv[1]), Path(sys.argv[2]))
