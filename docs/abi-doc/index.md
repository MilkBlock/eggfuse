# EggFuse ABI Doc

Choose an entry by the action you need to perform. The CPU runner and the research receiver share a Rust execution design. Their input contracts and supported revisions differ.

| Contract | Status and source version | Input → result |
|---|---|---|
| [Run a compiled program](cpu.md) | Implemented · CPU main `9d266eec` | Flat source → compiled plan → native state and counters |
| [Execute named Cells](receiver.md) | Implemented · research `505a8a8f` and packaged worker source | Explicit versioned parent ports → verified effects and receipt |
| [Unify execution boundaries](proposals/execution.md) | Draft for review | How both entry points could describe the same public boundary and comparable outcomes |

For resettable training tasks and optional imitation examples, open the [EggFuse Data ABI Doc](https://github.com/MilkBlock/eggfuse_data/blob/codex/training-data-abi/docs/abi-doc/index.md). The two documentation revisions can advance independently. Contract pages link to the pinned implementation they describe.

## Read locally

Install [aidedoc](https://github.com/MilkBlock/aidedoc) once with `uv tool install git+https://github.com/MilkBlock/aidedoc.git`, then run `aidedoc` from this checkout. Edit Markdown under `docs/abi-doc/` and list historical revisions in `aidedoc.toml`.
