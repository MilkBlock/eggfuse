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

## 参数规模实验

每次比较模型参数规模，所有规模（含基线）都必须从训练第 0 步开始。按目标架构和记录的种子初始化全部参数，建立全新的优化器、学习率调度和训练计数。只有恢复同一次从零训练的中断时才可读取其检查点。继承已有学生、教师或小模型权重的实验单独标记为迁移学习。

配对实验固定数据版本、训练与留出划分、样本顺序和评测协议。记录代码版本、复现命令、随机种子、初始化权重摘要、参数量、超参数、实际曝光量、更新数和计算预算。使用相同的验证指标选择训练配置，并在独立留出集报告结果。训练流程的优劣以给定预算下的实测结果为准。

## EggFuse Data Pipeline 固定术语

仅适用于 EggFuse 数据工作。以下单词是环节名，P 生产、S 选题、R 读取沿用基准分层，P0/P1 等是任务优先级。按职责定位，允许融合、分支和跳过，不能把未经过的步骤算入成绩。

- **取材**　取得真实程序、规则与初始输入，固定来源和划分。
- **编译**　把来源转成可执行 IR、初始图和基础 Recipe 目录。
- **执行**　首次运行原程序，生成含 Apply、具名 REF、Run 发布与贡献的计算轨迹。
- **载入**　读取签名轨迹及所需目录。复用旧轨迹从这里起算。
- **核对**　检查原始历史与公开证据。注明逐帧重跑或归档核对。
- **组合**　从真实 Apply 依赖构造候选，确定内部接线和外部槽位。
- **筛选**　检查候选可编码性、队列和冲突，选出本次替换位置。
- **签发**　通过原始对照、隔离与上下文试验取得原生活凭证。
- **替换**　在完整历史中联合执行选中的 Higher，产生混合轨迹。
- **重放**　另开原生世界重跑混合轨迹，对齐回执及公开帧。
- **归档**　序列化证据包，按内容存储并读回核对摘要。
- **复验**　第二条独立链从来源重新生成并核对归档结果，不继承首链活凭证。
- **交付**　核对计数、去重并提交可恢复清单。明确请求去重或全局 Cell 去重。
- **准入**　按质量、划分、授权与去重规则确定可训练库存。
- **选题**　按预算和策略从已核验池选择训练样本。
- **读取**　按样本索引取出轨迹或页。
- **投影**　把轨迹转换成模型的输入、监督目标和掩码。
- **曝光**　统计真正参与损失的完整动作。

- 每次方案、任务、进度、提交说明和结果都须用上述词点明实际改动环节与测量范围，例如「改动【组合】｜实测【载入→交付】」。非连续区间逐项列出。注明入口、基线、输入、计时起止、未覆盖环节、分子分母与正确性证据。合并计时须列出所含环节，嵌套计时不得相加。不把候选、重放步骤、请求或重复交付当成新增合格 Cell。
- 开工前对照实际代码、调用链和计时边界。**一旦发现实际 Pipeline 与本节定义不同，立即主动告诉用户**，写明原定义、实际行为、代码位置、影响的历史结论与建议修订。不得默默改名、改口径或继续沿用失效对照。待核清后同步 AGENTS.md、迁移方案和飞书。重大语义变更仍遵守原审批规则。
- 已知路径差异包括以下两种。通用 replay_joint 在调用方载入后从核对走到重放，未选中时提前返回。sealed Delivery 在入口过滤已交付请求，首链归档后独立复验再交付。均可直接读旧轨迹。不代表从取材到准入。按实际路径报告。
