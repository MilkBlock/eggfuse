# Repository workflow

- Default to the local debugger workflow: `python3 tools/egglog_debugger/server.py --port 8080`.
  Do not push `gh-pages`, rebuild the published site, or fetch the published URL for
  verification unless the user explicitly asks for a release; the network budget is limited
  and each deploy/verify ships and downloads tens of MB.

- Maintain Git history as part of completing implementation work: after a coherent change passes its relevant checks, create a focused Conventional Commit with a scope. Report its short commit ID.
- Preserve the immutable `egglog-baseline` tag. Keep local kernel changes, experiment infrastructure, and experiment results distinguishable from the pristine upstream import.
- Inspect the index and working tree before staging. Commit only work belonging to the current task; preserve unrelated changes and do not rewrite existing history without user authorization.
- Do not track build directories, Python caches, generated binary mutation streams, or credentials. Commit the reproducible experiment sources and relevant text results.
- Document whether a result measures a standalone prototype or the actual egglog runtime. Do not describe logical rule matches as committed mutations.

## 数据供给与扩容前必须核查已有 DSL

- EggFuse 已有多 DSL 语料、签名训练来源、初态生成器与采样器。回答数据规模或质量问题、判断瓶颈、设计扩容或新建生成器前，先查本机 ABI Doc 的 [.egg 全文件索引](docs/abi-contracts/egg-source-index.json)、[Git 来源](docs/abi-contracts/egg-sources-git.json)和 [Playground 目录](docs/abi-contracts/playground-catalog.json)。再按任务核对训练仓的 `docs/DATASET_AUDIT.md`、`docs/COMPOSE_GENERATION.md`、`docs/DATASET_FACTORY.md` 及 `python/eggfuse/training/teachers/` 下的 `ds_sources.py`、`ds_compose.py`、`dsl_strategy.py`、`scale_dsl.py`。优先复用已有实现，提出新方案时说明已核实的缺口。
- 区分项目收录、可编译、Native 实测、训练准入、当前入口已接入和实际曝光。按来源标明版本、时间、分母和证据，分开计文件、母 DSL、编译程序、初态和去重完整 Cell。目录中的重复文件、生成变体和诊断回放不能直接计入独立训练容量。
- 单个入口（如 `fresh.py`）的白名单或单批产量只能说明该入口或该批次的覆盖。不得据此断言项目缺少 DSL 或推算全项目产能。未核实的来源注明未知和原因。保持原有训练准入与开发、留出划分，收录或回放成功不自动授予训练权限。

## EggFuse 数据集与 Metrics 的 ABI 文档

- 在本机 AideDoc 工作台维护数据集和指标。入口由 `aidedoc.toml` 指定，更新 [总览](docs/abi-contracts/overview.json)、[质量对照](docs/abi-contracts/dataset-quality.json) 和 [Metrics](docs/abi-contracts/metrics.json)。只改 Markdown 或单独生成 HTML 不能算网站同步。站点内容更新不包含公开发布或删除。
- 数据集新增、变更或停用时，保留旧编号、别名和父版本，记录发布与顺序摘要、适用范围、实测日期和证据。用同版 Metrics 比较训练池，分开发布库存、合并池、抽样预测、实际曝光和损失参与。分叉、目标切换、Native 合法性分列。缺测注明原因。
- Metrics 变更时逐组核对训练仓的 `python/eggfuse/metrics/views.json`、`registry.py`、收集器和报告入口。写明字段、单位、聚合方法、分子分母、缺失状态和适用协议。保留已发布版本供比较，新增入口从总览可达。
- 每个数据集都在 ABI 质量表对应行下内嵌真实抽样与 Token 回放，沿用 AideDoc 同一站点和端口。不得要求另开站点或跳转。用 [项目启动入口](docs/abi-explorer/README.md) 验证，明确可读分片、继承范围、分母和版本。回放使用可追溯的实际记录，区分绑定时的公开图、事后目标与 Native 状态。分片不可用时标明缺口。样本留在本机，禁止用合成示例代替。
- 交付前执行 `aidedoc check`，从本机总览打开两个页面，核验版本、表格和字段查找。注明所用训练仓快照，不将诊断面板当作训练许可。
