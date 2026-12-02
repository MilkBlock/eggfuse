"""Regression tests for native comparison and installable package boundaries."""

import gzip
from contextlib import redirect_stderr
from io import StringIO
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from eggfuse.ripsat.data import initial_rows
from eggfuse.ripsat.viz import read_comparison, visualize


class PackageComparison(unittest.TestCase):
    def test_compare_explains_cpu_export(self):
        from eggfuse.ripsat.cli import main

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "state.json").write_text("{}")
            output = root / "graph.html"
            errors = StringIO()
            with patch("sys.argv", ["ripsat", "compare", tmp, str(output)]), redirect_stderr(errors):
                with self.assertRaises(SystemExit) as stop:
                    main()
            self.assertEqual(stop.exception.code, 2)
            self.assertIn("comparisons.jsonl.gz", errors.getvalue())
            self.assertIn("ripsat evaluate", errors.getvalue())
            self.assertFalse(output.exists())

    def test_same_constructor_rows_still_require_equality(self):
        world_graph = initial_rows(
            [("Sin", ("RipenInput", 7)), ("Cos", ("RipenInput", 7))]
        )
        closed = json.loads(json.dumps(world_graph))
        closed[-1]["values"][-1] = closed[-2]["values"][-1]
        world = {
            "uid": "test",
            "initial": world_graph,
            "final": closed,
            "entry": "<unsafe>",
        }
        result = {
            "windows": [
                {"before": world_graph, "run": 1, "end": True, "raw": [], "paid": 0}
            ],
            "final": world_graph,
            "tape": [],
            "reason": "model_end",
            "credit": {"origins": []},
        }
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch("eggfuse.ripsat.viz.shutil.which", return_value=None),
        ):
            path = visualize(world, result, Path(tmp) / "comparison.html")
            html = path.read_text()
            self.assertIn("尚未达到参考终图", html)
            self.assertNotIn("<unsafe>", html)
            self.assertIn("&lt;unsafe&gt;", html)
            self.assertIn("Run 1", html)
            self.assertIn("ArrowLeft", html)
            other = {**world, "initial": initial_rows([("RipenInput", 99)])}
            with self.assertRaisesRegex(ValueError, "different initial"):
                visualize(other, result, path)

    def test_record_lookup(self):
        with tempfile.TemporaryDirectory() as tmp:
            with gzip.open(Path(tmp) / "comparisons.jsonl.gz", "wt") as f:
                print('{"world":1}', file=f)
                print('{"world":2}', file=f)
            self.assertEqual(read_comparison(tmp, 1)["world"], 2)
            with self.assertRaises(IndexError):
                read_comparison(tmp, 2)
            with self.assertRaises(ValueError):
                read_comparison(tmp, -1)
