#!/bin/sh
# Usage: sh build-wasi.sh EGGFUSE_GIT FRESH_BUILD_DIRECTORY
set -eu
repo=$(cd "$1" && pwd)
mkdir "$2"
cd "$2"
rev=505a8a8f6f3d4aff43826daca773fe100f2c0b78
git -C "$repo" archive "$rev" engine Cargo.lock | tar -xf -
mkdir oracle
cp Cargo.lock oracle/Cargo.lock
git -C "$repo" show 9d266eec:benchmarks/ripsat-cell-completion/eggfuse/ripsat/assets/corpus_worker.rs > worker.rs
python3 - <<'PY'
from pathlib import Path
p=Path("engine/cell-runtime/Cargo.toml")
s=p.read_text();line='mimalloc = { version = "0.1", default-features = false }'
assert s.count(line)==1;p.write_text(s.replace(line,""))
p=Path("engine/cell-runtime/src/lib.rs")
s=p.read_text();line="pub use mimalloc::MiMalloc as RuntimeAllocator;"
assert s.count(line)==1;p.write_text(s.replace(line,"pub use std::alloc::System as RuntimeAllocator;"))
PY
cat > oracle/Cargo.toml <<'CARGO'
[package]
name="ripsat-window-worker"
version="0.1.0"
edition="2021"
[[bin]]
name="ripsat-window-worker"
path="../worker.rs"
[dependencies]
eggfuse-cell-runtime={path="../engine/cell-runtime",features=["cell-token-ept","cell-token-replay","slot-transfer-audit","spine-blocks","iterative-bake"]}
serde_json={version="1",features=["float_roundtrip"]}
CARGO
cargo build --release --target wasm32-wasip1 --manifest-path oracle/Cargo.toml
