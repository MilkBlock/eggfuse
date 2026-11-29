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

        def run(ir, requests, *, through=None, audit_next=False):
            packet = {"initial": ir, "requests": requests}
            if through is not None:
                packet["through"] = through
            if audit_next:
                if through is None:
                    raise ValueError("audit requires explicit Run boundary")
                packet["audit_next"] = True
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


def resolve_worker(path=None):
    """Use the named-request worker from this package or the selected build."""
    import shutil

    candidate = (
        path or os.environ.get("RIPSAT_WORKER") or shutil.which("ripsat-window-worker")
    )
    if (
        not candidate
        or not Path(candidate).is_file()
        or not os.access(candidate, os.X_OK)
    ):
        raise FileNotFoundError(
            "Set RIPSAT_WORKER to the executable, or run ripsat build-worker."
        )
    return Path(candidate).resolve()


def build_worker(checkout, build):
    """Compile the packaged worker against a compatible EggFuse research checkout."""
    import shutil

    build = Path(build).resolve()
    checkout = Path(checkout).resolve()
    source = Path(__file__).with_name("assets") / "corpus_worker.rs"
    build.mkdir(parents=True, exist_ok=True)
    project = build / "ripsat-worker"
    project.mkdir(exist_ok=True)
    runtime = checkout / "engine/cell-runtime"
    if not (runtime / "Cargo.toml").is_file():
        raise FileNotFoundError(f"Missing EggFuse runtime at {runtime}")
    (project / "Cargo.toml").write_text(
        '[package]\nname="ripsat-window-worker"\nversion="0.1.0"\nedition="2021"\n'
        '[[bin]]\nname="ripsat-window-worker"\npath='
        + json.dumps(str(source))
        + "\n[dependencies]\neggfuse-cell-runtime={path="
        + json.dumps(str(runtime))
        + ',features=["cell-token-ept","cell-token-replay","slot-transfer-audit","spine-blocks","iterative-bake"]}\n'
        'serde_json={version="1",features=["float_roundtrip"]}\n'
    )
    shutil.copyfile(checkout / "Cargo.lock", project / "Cargo.lock")
    subprocess.run(
        [
            "cargo",
            "build",
            "--release",
            "--manifest-path",
            project / "Cargo.toml",
            "--target-dir",
            build / "target",
        ],
        check=True,
    )
    return build / "target/release/ripsat-window-worker"
