"""Installed-wheel tests for the full native protocol and independent worker parity."""
import json
import os
from importlib.resources import files
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from eggfuse.ripsat.native import capture_session, receiver


class NativeBackend(unittest.TestCase):
    def setUp(self):
        self.program = Path(str(files("eggfuse.ripsat").joinpath("assets", "calculus.json")))
        self.initial = json.loads(self.program.read_bytes())["initial"]

    def exercise(self, worker, tmp):
        frames = Path(tmp) / "capture.jsonl"
        with capture_session(worker, self.program, frames) as capture:
            trace = capture(self.initial)
        with receiver(worker, self.program) as (replay, frames):
            initial = replay(self.initial, [], through=0)
            self.assertEqual(initial["committed_runs"], 0)
            visible = [json.loads(row) for row in frames.read_text().splitlines()]
            self.assertTrue(visible)
            audit = replay(self.initial, [], through=0, audit_next=True)
            self.assertIn("offline_next", audit)
            result = replay(self.initial, trace["requests"])
            self.assertEqual(result["final"], trace["final"])
            self.assertGreater(result["counts"]["accepted"], 0)
            self.assertEqual(result["credit"], trace["credit"])
        return trace, initial, visible, audit, result

    def test_installed_extension_is_default(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, clear=False):
            os.environ.pop("RIPSAT_WORKER", None)
            with patch("subprocess.Popen", side_effect=AssertionError("unexpected worker process")):
                self.exercise(None, tmp)

    @unittest.skipUnless(os.environ.get("RIPSAT_TEST_WORKER"), "independent worker not configured")
    def test_independent_worker_matches_receipts_and_public_frames(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, clear=False):
            os.environ.pop("RIPSAT_WORKER", None)
            native = self.exercise(None, tmp)
            worker = self.exercise(os.environ["RIPSAT_TEST_WORKER"], tmp)
            self.assertEqual(native, worker)
