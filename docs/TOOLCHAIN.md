# EggFuse 工具链

按你手上已有的输入选择入口。下表中的 Cargo 路径相对于 EggFuse 仓库；Harmonic 和 Data 是独立仓库。文末给出了本机已经核对过的绝对路径和版本。

| 手上的输入 → 想得到的结果 | 用哪个程序 | 输出 / 核验依据 |
|---|---|---|
| 自定义 flat `.egg` → 可执行的 CPU 程序 | `cargo cell-compile --source INPUT --output NEW_DIR`；内置案例可用 `--case sum-bits` | 检查过的 `program.json`。包括静态 Recipe、接口和源 Run 调度。编译及 Bake 配置见 [compiler guide](../tools/cell-compiler/README.md)。 |
| CPU 程序 → 终图、执行计数、性能 | `cargo cell-run --program PROGRAM --output NEW_DIR`；同一程序基准用 `cargo cell-bench --program PROGRAM --repeat 5` | `state.json`、`report.json` 和基准计时。检查跨 Run 等价性可用 `--reference-program`；sum-bits 的选择等价另有专用验收。 |
| 训练过的 Spine seed → 迭代优化的 CPU 目录 | `cargo cell-iterate --program SEED --output NEW_DIR --rounds 4 --objective rhs-lookups` | 在已有执行接口上迭代 Bake 和测量工作量；其训练对象是编译目录。神经 BAKE 的轨迹、Higher ABI 和执行证据另见下文。 |
| 局部 `.egg` → 直接检查 typed IR | Rust example `compile_local_source compile --source INPUT --output NEW_DIR` | `program.json`、`lowering.json`。这条捷径跳过 Bake 发现，适合对照 Recipe 接线与取证。 |
| `program.json` → 原生 Teacher 带、逐 Run 公开帧、逐请求收益 | 研究版 `cell_token_replay` 的 EPT 构建，本机名为 `ept-receiver` | `capture` 写完整具名请求；`reference` 独立执行；`replay` 消费指定请求。启用 `--memory` 和 `--ept-origins` 可同时取得端口更新和有效操作归属。下节有实跑样例。 |
| 模型提案 → 原生自主执行 | 同一 receiver 的 `online` 路径；Pass-3 驱动在 Harmonic 的 `experiments/pass3_local/native.py` | 策略按当前公开视图选择完整请求，Runtime 核验并发布。离线 `--recall` 可核验显式反事实请求，其标签只用于评估或监督。 |
| 初始 calculus 图 → 数据集、权重、独立终图、对比图 | Python 发行包 `eggfuse` 的 `ripsat` 命令 | 六个子命令依次覆盖 worker 构建、采集、复核、训练、评估和 HTML 可视化。见 [包文档](../benchmarks/ripsat-cell-completion/PACKAGE.md)。 |
| 原生 DSL 或 Higher 数据批 → 可独立审核的交付 | EggFuse Data 的 `producers/native_calculus`、`producers/mixed_ref`、`audit/` | 查该批的 `batches/<批号>/README.md`、数据契约、原生回执和拆分记录。该库还包含标为 `FiniteSets/1` 的参考解释器数据，证据等级单列。 |
| 训练分片 → 可修改的 PyTorch 模型与实验 | Harmonic 的 `math_mini_primitive/model.py`、`math_mini_composition/model.py` 或 `ripsat_small_v4/model.py` | 前两者是用户可修改的 demo；v4 是 Page 级 Causal Continuation。特定研究的权重、输入编码、训练入口和原生驱动应配套使用。 |
| 真实 EggCC Pass-3 → 大域 Binding 数据与评估 | Harmonic `experiments/address_domain/` 和外盘数据工厂 | 数据工厂核验具名 REF、版本、公开类型域和终图；`data.py` 读取训练分片，`train.py` 训练，`milestones.py` 组织域曲线、原生完整调用和预算评估，`archive.py` 核对权重、账本及 SwanLab 已服务曲线。 |
| 已有 BAKE 实例 → 注册、跨页复用、语义验收 | Harmonic `experiments/instance_bake/`、`saturation_bake/`、`page_registration/`、`ripsat_small_v4/vocabulary.py` | 来源实例、内部接线、外部接口、目录快照与独立执行回执。编译环境的 GPU/Metal 加速实验在 `experiments/compiled_apply/`，须按支持范围核对原生结果。 |

## 跑通一条最短原生证据链

下面使用本机已有的两个二进制。先切到本 EggFuse 仓库，以已挂载的外盘创建新目录。研究 receiver 的位置、构建特性和参数顺序都很重要。

```sh
(
  set -eu
  mount | grep -F ' on /Volumes/EggFuseCorpus (' >/dev/null
  out=$(mktemp -d /Volumes/EggFuseCorpus/toolchain-check.XXXXXX)
  export TMPDIR="$out" EGGFUSE_REPLAY_FIELD_VALUES=1
  cc=/Volumes/EggFuseWorkspace/worktrees/eggfuse/target/release/examples/compile_local_source
  rx=/Volumes/EggFuseOutputs/research/p0-3mm/ept-receiver
  "$cc" compile --source benchmarks/ripsat-cell-completion/math-20-purified-v1.egg --output "$out/local"
  p="$out/local/program.json"
  t="$out/tape.json"
  "$rx" capture "$p" "$t" time > "$out/capture.json"
  "$rx" reference "$p" "$t" time > "$out/reference.json"
  "$rx" replay "$p" "$t" time --memory "$out/public.jsonl" --ept-origins > "$out/replay.json"
  echo "$out"
)
```

在 2026-12-03 本机核对中，三份回执的 `state_sha` 均为 `55c97e6d9913c51e16d994ed7b0f2835a15e1489be333e3dbfd90d3fe9fed58a`。两次 Run、两枚具名请求，重放接受两枚，unused 为零，原生拒绝为空。请求 1 和 2 在 EPT 账本中分别贡献 1 和 0 个有效操作。相同 `program.json` 也由独立 CPU 可执行文件读入，生成了 `state.json` 和 `report.json`。该案例验证工件互通；两个执行器之间的完整图等价和吞吐需要各自的正式验收。

**如何选择证据。** 看“模型发出了什么”读请求带；看“当时能看到什么”按 Run 重建公开帧，应用更新与退役，保留 `(owner, op, version)`。看“执行贡献了什么”读重放的 EPT origins；recall 里匹配的原请求编号只标识请求。看“是否达到参考终图”使用独立原生结果。对 reviewed sum-bits，运行 `python3 benchmarks/marker-handoff/choice_diagnosis.py ARTIFACT_ROOT OUTPUT.json`，仅 exit 0 且 `status=pass` 为通过。[契约与所需输入](../benchmarks/marker-handoff/choice-diagnosis.md)

## 从已核验的数据出发

八规则 calculus 与 EggCC Pass-3 是两条可独立使用的路径。

- **calculus。** `ripsat collect` 使用 egglog CLI 及 EggFuse 原生 worker。已有数据的 `ripsat train` 可直接用 PyTorch 离线训练；`ripsat evaluate` 和 `verify` 需要对应 worker，其路径可用 `RIPSAT_WORKER` 指定。用户模型可在 Harmonic 中编辑，`uv run python -m math_mini.compare` 用相同测试口径比较配置。权重目录与原生评估目录是两个工件。
- **EggCC。** 输入由捕获清单中的原始程序、Pass、源文件哈希及调度确定。当前语料工厂 `verify_batch.py` 校验捕获、参考执行、具名请求和逐版本类型域；`prepare_training.py` 生成零拷贝训练布局，并逐程序用正式的 `NativePairs` 读取。训练视图所需文件包括 `program.json`、`native.json`、`tape.json`、`frames.gz`。只给后段 frame delta 无法还原完整决策状态。跨调度复用时应对齐 Recipe IR；同一个程序在改变调度后可能重新分配 Recipe 编号。
- **训练、复现、追踪。** Addressing 实验的配置及真实模型构造分别在 `experiments/address_domain/train.py` 与 `experiments/cem_capacity/common.py`。同目录 README 记录环境变量和启动方式。本机已启动的 A/B/C 使用自己的冻结数据版本。SwanLab 用于比较学习曲线和原生预算指标；账本、权重和原始证据始终保存在外盘。局部集合熵、静态类型 Mask 及冻结权重对照有单独工作树。

## 看哪一种图

| 问题 | 入口与输入 |
|---|---|
| 初始图、目标闭包与模型完成结果差在哪里？ | `ripsat compare EVALUATION_DIR result.html --index 0` 读取评估目录的 `comparisons.jsonl.gz`。现成可打开的例子在 Harmonic 的 `math_mini/reference/complete.html` 和 `incomplete.html`。 |
| 一个 Bake 出来的 Cell 内部如何接线？ | `ripsat-view CATALOG --program PROGRAM -o cells.html --no-open`。从源代码可在 `tools/ripsat-view` 内执行 `python3 -m ripsat_view`。加 `--egraph` 可按需查看 RipenInput 的 e-class/e-node，需 Graphviz。 |
| 每个 Run 谁签发了哪个 Token，何时发布或退役？ | `ts_viz SHARD --program PROGRAM -o trace.html --no-open`。输入是该查看器支持的 Token Stream shard；普通的 `tape.json` 或一行 EPT 汇总没有完整发布历史。[查看器格式与键盘操作](../tools/ripsat-view/README.md) |
| 跨 Stage、Marker 或运行指标怎样演化？ | 独立的 `eggfuse-viz` 工作树，`python3 server.py --port 8081`；其 `import_report.py` 和 `import_checkpoint.py` 将支持的归档转换为可点击的本地视图。 |
| 多个训练与评估 run 如何对比？ | 实验的 SwanLab 目录与服务要对应。本机 Addressing 数据库位于 `/Volumes/EggFuseAddressing/SwanLab`，现有服务 `http://127.0.0.1:5096`。历史 math_mini 有独立的 `python -m math_mini.dashboard` 入口。 |

## 本机源码与工件定位

| 内容 | 绝对位置 |
|---|---|
| 本页对应的 EggFuse CPU、Rust 编译器、RipSat 包源码、查看器 | `/Users/mineralsteins/.codex-minato/worktrees/21ee/egg_layout` |
| 具名请求 receiver 的 Rust example 源码快照 | `/Volumes/EggFuseOutputs/unified-native/src/cell-runtime/examples/cell_token_replay.rs` |
| RipSat Python 发行分支及 CI | `/Volumes/EggFuseWorkspace/worktrees/eggfuse-python-release`，`.github/workflows/python-package.yml` |
| 可修改的 Harmonic 示例仓库 | `/Volumes/EggFuseWorkspace/repositories/eggfuse_harmonic` |
| 当前 Addressing 模型、训练、验收代码 | `/Volumes/EggFuseAddressing/harmonic` |
| 独立 Mask 与全量 Loss 审计 | `/Volumes/EggFuseCapacity/static-mask-work` |
| EggFuse Data 证据契约与原生 calculus 数据生产器 | `/Volumes/EggFuseWorkspace/repositories/eggfuse_data` |
| 混合 REF 数据生产及审核 | `/Volumes/EggFuseWorkspace/worktrees/eggfuse-data-b002` |
| 当前 Pass-3 数据工厂与核验清单 | `/Volumes/EggFuseCorpus/batch01`；`verified-manifest.json` 和 `training-view.json` |
| 训练权重、语料版本、原生预算回执、成本账本 | `/Volumes/EggFuseCapacity/scaling` |
| Stage / Cell Viewer | `/Users/mineralsteins/Repos/egg_related/eggfuse-viz` |

本次核对的版本为 CPU 研究树 `fc01df69`、Harmonic 示例 `ba37aad`、Addressing 研究树 `0e6255b`、Data 批 001 `0776858`、批 002 `410dcd8`、Python 发行工作树 `52019ab0`。已安装的 `eggfuse` 为 0.2.1，SwanLab 为 0.10.6。外盘另有名为 `eggfuse` 的早期 Python 投影编译原型 0.2.0；复现 calculus CLI 请使用 Harmonic 的锁文件或上表中的发行工作树。二进制的精确指纹可在数据工厂的来源清单中核对。
