# eggfuse

[EggFuse ABI Doc](docs/abi-contracts/overview.json) opens the single-page guide to the execution and Token contracts. Use the [project AideDoc entry point](docs/abi-explorer/README.md) for the ABI workspace with inline dataset replay. To install it once, run `uv tool install git+https://github.com/MilkBlock/aidedoc.git`. Each [contract file](docs/abi-contracts/) contains the interface fields, examples and versions used for comparison.

The Cell CPU compiler turns a flat egglog source program into a checked execution plan. The standalone CPU engine executes that plan and exports the resulting graph. Run these commands from the repository root with a stable Rust toolchain.

```sh
cargo cell-compile --case sum-bits --output out/cell-sum
cargo cell-run --program out/cell-sum/program.json --output out/cell-run
cargo cell-bench --program out/cell-sum/program.json --lane filtered --repeat 5 --verify-stages
```

Use fresh output directories. To compile your own program, replace `--case sum-bits` with `--source my.egg`. The compiler runs structural-key rewriting, native Analyze/Bake, marker selection and Recipe lowering. The runtime writes the final graph to `state.json` and execution counters to `report.json`.

For performance comparisons, run the same artifact with `--lane baseline`, `--lane nodes` and `--lane filtered`. The optional stage audit compares the selected CPU lane against the baseline on the initial graph and each Run's graph, bindings and schedule. See the [compiler and benchmark guide](tools/cell-compiler/README.md) for supported inputs and the known native endpoint discrepancy.

The [research snapshot](https://github.com/MilkBlock/fractal_egraph/tree/bf5b4539d09ad96473e40875868a8f4f02d6add5) contains the Metal engine, Python compiler and experimental benchmarks.

## Python native execution

The [Python / PyO3 ABI](docs/abi-contracts/python-native.json) describes the compiled program, teacher capture, named-request packets, Run boundaries and published frames. In `aidedoc`, select **python-native** to compare `0.3.0-pyo3` with `0.2.1-worker`. The draft uses `eggfuse._native.NativeProgram`; an explicit `worker=` or `RIPSAT_WORKER` selects the external executable. A macOS arm64 wheel reproduced the independent worker’s captures, Run-boundary receipts, published frames and stale-reference rejection on CPython 3.12, 3.13 and 3.14.

## Cell Token ABI by feature

| Feature | Consumer and contract |
|---|---|
| [Token · BAKE / Recursive BAKE](docs/abi-contracts/token-bake.json) | 模型选择实际计算实例，离线编译与注册使用独立回执。 |
| [Token · Native Higher](docs/abi-contracts/token-higher.json) | 原生研究 receiver 的两种目录格式；使用前须核对入口和载入的目录。 |
| [Token · Native Request / Port REF](docs/abi-contracts/token-native.json) | PyO3 propose 的 requests 数组元素。示例来自随包 calculus.json 的真实 capture。 |
| [Token · Page Continuation / 动态注册](docs/abi-contracts/token-page.json) | Harmonic 模型本地词表；签发时解析为具名请求。 |
| [Token · Partial Binding / Thinking](docs/abi-contracts/token-partial.json) | 研究分支的草稿对象及其作用域。 |
| [Token · CELL_REF / PORT_REF](docs/abi-contracts/token-relative.json) | Harmonic 混合粒度调用在公开 Page 内降为精确 Premise。 |
| [Token · Speculative Output / DAG](docs/abi-contracts/token-speculative.json) | 实验分支内的提前输出引用。 |

The [EggFuse Python package](benchmarks/ripsat-cell-completion/PACKAGE.md) provides PyTorch Cell Completion, dataset collection, native evaluation and graph comparisons.

[Browser RipSat](demos/ripsat/README.md) runs frozen neural inference and the native WASI receiver locally. Open **browser-ripsat** in AideDoc for the live graph and ABI.
