import json
import os
import subprocess
import tempfile
from contextlib import contextmanager
from pathlib import Path


def selected_worker(path=None):
    """An explicit executable selects independent process replay; None uses PyO3."""
    configured = path if path is not None else os.environ.get("RIPSAT_WORKER")
    return resolve_worker(configured) if configured is not None else None


@contextmanager
def _session(worker, program, frames, *, propose):
    executable = selected_worker(worker)
    if executable is None:
        from eggfuse._native import NativeProgram

        engine = NativeProgram(Path(program).read_text(encoding="utf-8"))
        method = engine.propose if propose else engine.capture

        def exchange(packet):
            return json.loads(method(json.dumps(packet), str(frames)))

        yield exchange
        return

    args = [executable, program, frames]
    if propose:
        args.append("--propose")
    with subprocess.Popen(
        args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
        env={**os.environ, "EGGFUSE_REPLAY_FIELD_VALUES": "1"},
    ) as proc:
        def exchange(packet):
            proc.stdin.write(json.dumps(packet) + "\n")
            proc.stdin.flush()
            line = proc.stdout.readline()
            if not line:
                raise RuntimeError(f"Native worker exited without a receipt (status {proc.poll()})")
            return json.loads(line)

        try:
            yield exchange
        finally:
            proc.stdin.close()
        if proc.wait():
            raise RuntimeError("Native worker failed")


@contextmanager
def capture_session(worker, program, frames):
    """Capture and independently replay a teacher tape with the chosen backend."""
    with _session(worker, program, frames, propose=False) as capture:
        yield capture


@contextmanager
def receiver(worker, program):
    with tempfile.TemporaryDirectory() as tmp:
        frames = Path(tmp) / "frames"
        with _session(worker, program, frames, propose=True) as exchange:
            def run(ir, requests, *, through=None, audit_next=False):
                packet = {"initial": ir, "requests": requests}
                if through is not None:
                    packet["through"] = through
                if audit_next:
                    if through is None:
                        raise ValueError("audit requires explicit Run boundary")
                    packet["audit_next"] = True
                result = exchange(packet)
                if through is not None and result.get("committed_runs") != through:
                    raise ValueError("receiver did not certify requested Run boundary")
                return result

            yield run, frames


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
