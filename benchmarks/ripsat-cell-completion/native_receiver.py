"""Persistent offline native receiver with a fresh graph per supplied entry."""

import json
import os
import subprocess
import tempfile
from contextlib import contextmanager
from pathlib import Path


@contextmanager
def receiver(worker, program):
    with tempfile.TemporaryDirectory() as tmp:
        frames = Path(tmp) / "frames"
        proc = subprocess.Popen(
            [worker, program, frames, "--propose"],
            stdin=-1,
            stdout=-1,
            text=True,
            env={**os.environ, "EGGFUSE_REPLAY_FIELD_VALUES": "1"},
        )

        def run(ir, requests, *, through=None):
            packet = {"initial": ir, "requests": requests}
            if through is not None:
                packet["through"] = through
            proc.stdin.write(json.dumps(packet) + "\n")
            proc.stdin.flush()
            result = json.loads(proc.stdout.readline())
            if through is not None and result.get("committed_runs") != through:
                raise ValueError("receiver did not certify requested Run boundary")
            return result

        try:
            yield run, frames
        finally:
            proc.stdin.close()
            if proc.wait():
                raise RuntimeError("receiver failed")
