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
