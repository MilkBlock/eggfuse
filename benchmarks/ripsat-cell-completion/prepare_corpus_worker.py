"""Prepare the fixed native program and compile an offline capture/replay worker."""

import argparse
import json
from pathlib import Path
import shutil
import subprocess
from check_purified import FILE


def main():
    p = argparse.ArgumentParser()
    p.add_argument(
        "native_checkout",
        type=Path,
        help="checkout with cell-token-ept and replay support",
    )
    p.add_argument("build", type=Path, help="external APFS build directory")
    p.add_argument("compiler", type=Path)
    a = p.parse_args()
    path = a.build.resolve()
    path.mkdir(exist_ok=True, parents=True)
    source = Path(__file__).with_name("corpus_worker.rs").resolve()
    lib = a.native_checkout.resolve() / "engine/cell-runtime"
    (path / "Cargo.toml").write_text(f"""[package]
name="ripsat-corpus-worker"
version="0.1.0"
edition="2021"
[[bin]]
name="ripsat-corpus-worker"
path={json.dumps(str(source))}
[dependencies]
eggfuse-cell-runtime={{path={json.dumps(str(lib))},features=["cell-token-ept","cell-token-replay","slot-transfer-audit","spine-blocks","iterative-bake"]}}
serde_json={{version="1",features=["float_roundtrip"]}}
""")
    shutil.copy(a.native_checkout / "Cargo.lock", path / "Cargo.lock")
    subprocess.run(
        [
            "cargo",
            "build",
            "--release",
            "--offline",
            "--manifest-path",
            path / "Cargo.toml",
            "--target-dir",
            path / "target",
        ],
        check=True,
    )
    subprocess.run(
        [a.compiler.resolve(), "compile", "--source", FILE, "--output", path / "ir"],
        check=True,
    )


if __name__ == "__main__":
    main()
