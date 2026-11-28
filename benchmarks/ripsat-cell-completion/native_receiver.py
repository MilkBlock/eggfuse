"""Persistent offline native receiver with a fresh graph per supplied entry."""

from contextlib import contextmanager
import json
import os
from pathlib import Path
import subprocess
import tempfile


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

        def run(ir, requests):
            proc.stdin.write(json.dumps(dict(initial=ir, requests=requests)) + "\n")
            proc.stdin.flush()
            result = json.loads(proc.stdout.readline())
            return result

        try:
            yield run, frames
        finally:
            proc.stdin.close()
            if proc.wait():
                raise RuntimeError("receiver failed")
