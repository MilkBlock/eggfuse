# EggFuse Python 包

发行包名为 `eggfuse`。八规则微积分的单 Ruleset Completion 位于 `eggfuse.ripsat` 子包，命令行入口为 `ripsat`。给定初始 e-graph，PyTorch Transformer + Dynamic Pointer 提案完整具名 Cell；EggFuse 执行并发布下一轮公开状态。训练使用 Random Subset Completion、普通完整 Cell CE 和经原生确认的 END。

## 安装及工具链

从仓库根目录运行：

```sh
python -m pip install ./benchmarks/ripsat-cell-completion
ripsat --help
```

两 Run projection 实验现在使用独立发行包 `eggfuse-projection` 和导入名 `eggfuse_projection`。两个工具可以安装在同一新环境中。旧研究 checkout 的 `./python` 曾使用 `eggfuse` 这个发行名；复现该快照时请使用独立虚拟环境。[Projection 迁移与验证](../../tools/eggfuse-projection/README.md)

从旧发行包迁移时，先运行 `python -m pip uninstall eggfuse-ripsat`，再执行上面的安装命令。两个发行包共用旧导入路径和命令行文件。新版保留 `from ripsat...` 的兼容导入，新的代码示例统一使用 `eggfuse.ripsat`。

Python 3.11 及以上的普通 CPython 可加载 ABI3 扩展。安装对应平台的 wheel 后，`collect`、`verify`、`evaluate` 和 Python `complete()` 默认通过 `eggfuse._native` 在当前进程调用 Rust 执行器。安装源码分发包或上述本地 checkout 时，maturin 使用 Rust 工具链编译随包提供的原生库。模型权重和训练分片单独存放。

- **训练**直接读取已核验的分片；有跟踪需求时安装 `eggfuse[tracking]`。
- **采集**还需在 PATH 上安装 `egglog` CLI，对照从初始图到闭包的独立结果。采集使用 POSIX 文件锁。
- **独立进程回放**可通过 CLI 的 `--worker`、Python 的 `worker=` 或环境变量 `RIPSAT_WORKER` 指定已有可执行文件。显式参数优先。下例使用与内嵌库对应的研究版本构建独立 receiver，再对已采集的测试集进行核验。

```sh
git -C "$EGGFUSE_CHECKOUT" worktree add --detach "$BUILD/reference" 505a8a8f6f3d4aff43826daca773fe100f2c0b78
ripsat build-worker "$BUILD/reference" "$BUILD"
ripsat verify "$DATASET" --split test --worker "$BUILD/target/release/ripsat-window-worker"
```

## 直接使用 PyTorch

数据、模型和原生执行可以分别使用。已有分片可直接读成 map-style 样本列表，传给自己的 DataLoader。下面是参考模型的完整训练步骤；优化器、设备、批大小、采样器和保存时机由调用方控制。

```python
import json
from pathlib import Path
import torch
from torch.utils.data import DataLoader
from eggfuse.ripsat.batching import load_states, collate_cells
from eggfuse.ripsat.model import CalculusPointer

root = Path("dataset")
core = json.loads((root / "data/program.json").read_bytes())["source_core"]
model = CalculusPointer(len(core["tables"]), len(core["rulesets"][0]["rules"]), use_end=True)
loader = DataLoader(load_states(root), batch_size=64, shuffle=True, collate_fn=collate_cells)
optimizer = torch.optim.AdamW(model.parameters(), lr=5e-4)

for batch in loader:
    weights = batch.pop("weights")
    optimizer.zero_grad(set_to_none=True)
    log_p = model(**batch)
    loss = -(log_p * weights).sum() / len(batch["rows"])
    loss.backward()
    optimizer.step()
```

`collate_cells` 只做领域相关的整理：随机抽取本窗口的草稿子集，将公开端口补齐为 `rows[B,N,F]`，将 `draft` 与剩余 `targets` 写成整型张量，每行是 `(batch_index, rule, *parent_indices)`；短接口在右端用 −1 补齐。`end_states` 给出经核验的终态索引。参考模型用 Teacher Forcing 返回每个剩余完整 Cell 的联合 log 概率，再接各个 END 的 log 概率。`weights` 给同一状态的剩余目标均分权重，终态权重为 1，因此上面一行负对数似然保持原实验的逐状态 CE。仅调用 `model(rows)` 仍可读到该模型的 Memory 表示。

自定义模型可以直接消费这些张量，也可以给 DataLoader 传自己的 `collate_fn`。八规则参考模型采用二父解码；数据整理保留实际父数。仓库中 [可执行的训练示例](examples/train_torch.py) 展示了设备放置和标准 `state_dict` 的保存。

要让自己的模型走原生执行，可传入 `complete(model.eval(), initial, policy=sample)`，或 `evaluate(root, model.eval(), output, policy=sample)`。普通函数 `sample(model, public_frame, capacity, generator)` 返回不超过容量的非空提案列表（等长时也可直接返回整型 Tensor），每项是 `(rule, *parent_indices)`，或返回 `None` 表示 END。父索引按当前 `public_frame["updates"]` 的顺序编号。包负责同窗完全相同请求的合并、解析具名地址、签发与计量。回调只读取公开帧；参考终图只参与离线比较。内置采集、整图评分与 checkpoint 预设当前在八规则微积分上验收。

## 从采集到图对照

将 DATA 和 RUN 设为可写路径。以下为快速贯通示例；研究配置使用至少 500,000 次完整 Cell 曝光。训练和评估各使用新的输出目录。复用相同采集配置时，采集会读取已完成的分片并续写。

```sh
ripsat collect "$DATA" --train 32 --validation 8 --test 8 --jobs 2
ripsat verify "$DATA" --split train
ripsat train "$DATA" "$RUN/model" --worlds 32 --size 20k --batch 16 --exposure 1024
ripsat evaluate "$DATA" "$RUN/model" "$RUN/test" --budget 64 --seed 193
ripsat compare "$RUN/test" "$RUN/comparison.html" --index 0
```

在浏览器打开 `comparison.html`。默认显示模型停止时的结果；用 ← / → 回看每个原生发布窗口、模型当时提交的具体 Token、父引用版本和原生贡献。页内可展开初图、参考终图及模型的原生快照。安装 Graphviz 并使 `dot` 在 PATH 上，即可同时生成可展开的接线图。HTML 包含全部图和数据，可以离线打开。边序号为操作数位置，虚线框或分组框内的节点属于同一 e-class。

列表将模型产生的构造对齐到参考终图的等价类，标出初图已有、新增和仍缺的行。即使构造行全部出现，模型仍可能缺少合并；整图饱和判定会另行比较保留具体边界身份的完整图。每窗内的请求共享发布前快照。

## Python API

```python
from pathlib import Path
from eggfuse.ripsat.data import collect, verify, worlds, check_program
from eggfuse.ripsat.model import CalculusPointer
from eggfuse.ripsat.evaluation import load_model, complete, evaluate
from eggfuse.ripsat.viz import read_comparison, visualize

# root 是 collect 的输出目录；checkpoint 包含 config.json 和 weights.pt。
world = next(worlds(root, "test"))
model = load_model(checkpoint, check_program(root))
result = complete(model, world["initial"], budget=64, seed=193)
page = visualize(world, result, Path("comparison.html"))

# 也可以直接从原生评估账本导出某张图，无需再运行模型。
record = read_comparison(evaluation_directory, index=0)
visualize(record["world"], record["completion"], Path("saved-comparison.html"))
```

`CalculusPointer` 是 torch.nn.Module；前向输入是形状 [batch, 可见公开端口数, 4] 的整型张量和可选的当前窗口提案集合。八规则预设中的动作通过规则指针及两个父引用位置构成，签发前映射回 (token, op, version)。使用种子进行批量评估时会加上初图 UID 的前缀以生成图级种子，实际使用的种子写入每条 completion；单图 complete 直接使用传入的种子。

## 产物与检验

| 阶段 | 产物与口径 |
|---|---|
| collect | data/program.json、collection.json、压缩分片和 card.json。卡片报告 Uin、Uout、ER、已知 DEPTH 及 Unknown 数量；初图和终图均按结构隔离分区。新分片保留所有分区的初图、Teacher 终图、原始表达式和具名请求。 |
| verify | 从归档初图重新原生捕获、重放，核对边界固定的初图与终图、结构身份、目标与 END、DEPTH，以及已保存的 Teacher 请求。首次采集时 egglog CLI 独立核对初图和终图。 |
| train | 20k、100k、1m、10m 四档；默认 CPU。config.json、weights.pt、training.json 和 live.jsonl 记录参数量、训练时间、曝光、CE 及吞吐。预算按完整 Cell 目标曝光计；END 独立计数，最后一批可能跨过预算。 |
| evaluate | metrics.json 和 comparisons.jsonl.gz。记录整图饱和、Coverage、EPT、EPS、提前 END、重复率、DEPTH 分组、具名请求、原生回执、窗口和终图。统计只计真实执行；绘图与参考图比较在计时之外。 |
| compare | 可携带的离线 HTML。支持旧 Scaling checkpoint 和具有原生快照的旧测试分片。旧训练分片若仅存监督张量，可用于训练。 |

本地 SwanLab 使用安装额外依赖后的 `ripsat train ... --swanlog "$SWANLOG"`，以实际曝光记录训练和验证。安装命令为 `python -m pip install './benchmarks/ripsat-cell-completion[tracking]'`；使用 uv 且其解析器拦截 swanboard 预发行依赖时，可显式传入 `--prerelease allow`。可用 `swanlab watch "$SWANLOG"` 打开本地面板。CPU 已用于原生自主执行验收；训练可选择 CPU、MPS 或 CUDA。

对原生执行，`--policy autonomous` 允许模型 END；`fixed` 保留固定生成对照。历史无 END 权重可选 `historical-wor` 或 `historical-first`，因子化随机对照可用 `factorized-random`。预算为实际签发上限。参考终图和 Teacher 绑定始终只用于采集监督、离线比较与验收。

包迁移验收使用既有 1,134,537 参数权重、生成种子 193、实付上限 64。在原 160 个留出初图上，具名请求、每窗提案、回执、原生贡献、停止原因和终图逐项复现；144 张整图饱和。研究数据与实验结论见同目录 reasoning-scaling.md。

### Reading feature full lessons

`eggfuse.ripsat.feature_lessons.load_feature_lessons(path)` reads a versioned
JSON or gzip JSON document. Each lesson has one DL stage followed by its RL
playgrounds. Each stage records ABI availability, receipt-backed execution
opportunities and autonomous attempts and successes. An unmeasured autonomous
result has null counts. The loader checks record consistency and preserves the
offline evidence for the feature-specific replay tool.

```python
from eggfuse.ripsat.feature_lessons import load_feature_lessons

for lesson in load_feature_lessons("feature-lessons.json.gz")["lessons"]:
    for stage in [lesson["dl"], *lesson["playgrounds"]]:
        print(lesson["feature"], stage["level"], stage["opportunities"], stage["autonomous"]["status"])
```
