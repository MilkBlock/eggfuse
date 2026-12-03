# CPU program execution

**Implemented at EggFuse `9d266eec`.** Use the standalone Cell CPU engine to run a compiled schedule. The compiler supports flat egglog input within its documented lowering scope.

| Stage | Input | Output |
|---|---|---|
| `cargo cell-compile` | `--source FILE.egg` or a supported `--case`; a fresh output directory | Checked `program.json` |
| `cargo cell-run` | Compiled program and output directory | `state.json` final graph, `report.json` execution counters |

```sh
cargo cell-compile --case sum-bits --output out/abi-compile
cargo cell-run --program out/abi-compile/program.json --output out/abi-run
```

The Cargo alias starts the binary of `engine/cell-runtime`. It calls `Program::parse`, constructs the initial `Graph` and an `Executor`, then calls `execute_until`. Rust exposes `runtime.rs` under the module name `executor`. The CPU engine owns matching and execution in this mode. The compiler can use the bundled egglog during offline Analyze/Bake. The compiled CPU runner executes the resulting plan independently. The pinned compiler guide also records a sum-bits TermBop discrepancy against the native egglog endpoint. Match counts alone cannot establish committed effects or terminal equivalence.

[Cargo entry point](https://github.com/MilkBlock/eggfuse/blob/9d266eec02ba490a20b9ce84648c65739ea39643/.cargo/config.toml) · [CLI call chain](https://github.com/MilkBlock/eggfuse/blob/9d266eec02ba490a20b9ce84648c65739ea39643/engine/cell-runtime/src/main.rs) · [Module mapping](https://github.com/MilkBlock/eggfuse/blob/9d266eec02ba490a20b9ce84648c65739ea39643/engine/cell-runtime/src/lib.rs) · [Compiler scope and comparison limits](https://github.com/MilkBlock/eggfuse/blob/9d266eec02ba490a20b9ce84648c65739ea39643/tools/cell-compiler/README.md)
