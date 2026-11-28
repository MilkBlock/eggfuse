# 十亿枚完整 Cell Token 的原生训练语料

本实验使用实际的 Rust CCP v0.1 Runtime。生成器创建新程序与输入，编译 Recipe，记录每次 Submit 的完整具名请求、签名回执、逐请求有效操作、公开发布和终图。提交时使用与原生训练一致的地址与版本。每个程序按自身签名独立计量。所有原始数据保存于移动盘 `/Volumes/Extreme SSD/eggfuse-experiments/billion-cell-corpus`。

## 计量与独立性

十亿目标只累计可供应完整 Cell CE 的不同「原生决策状态 × 完整正向具名 Token」。每枚计入的请求必须在该状态实际签发、通过原生核验并获得正的有效操作归因。新生产数据每枚请求单独 Submit。其他已接受请求、失败回执和成本仍保存。未发现即时贡献的请求维持未知。核验重放、优化器曝光和离线 Teacher 的首次发现不重复计量。旧实验的 100,956 个前缀也没有加到此生产器的进度中。

历史试采曾将多枚请求放在同一页。现在训练读取器只接收旧页中第一个经核验有贡献的请求（若首项无贡献，该页不提供标签）。其余请求的实际轨迹贡献单列为 `unresolved_page_tail`。对中段页的末项进行了 16 次原生单签分叉，覆盖五个程序族。所有分叉都重建了完全相同的公开状态和回执前缀，确认了新增操作、发布端口的语义字段，以及实际导出的不可变关系行均位于原生参考图中。15 项的物理构造返回 ID 因分配顺序而改变。可变价格函数的操作数及结果字段参加完整比较。这次抽查未用于额外增加主计数。

合成程序涉及跨行路径、逆向路径、有序分叉、三边闭合和最低价格更新。扩展版随机化操作数接线、守卫上下文、算术、报告深度及跨阶段绑定。程序初始化与值随实例改变。锁定的既有语料程序和留出结构从独立清单读取，训练会拒绝重叠的整目录，并排除留出模板签名对应的目标。另预留两类未来图结构。程序指纹、归一化目录和源程序族分别统计。此语料当前没有 Higher Token，也缺少真实 EggCC 开放任务经验。价格合并不等于已覆盖全部 repair 场景。

状态的唯一性包含真实已签发的回执前缀。大量这样的状态仍可共享同一公开发布，因此额外报告 `observed_submission_publications`。不同状态的有效操作总数不等于全局不同语义效果数，后者目前没有通用的等价类证明，保留为空。

## 行为来源

同一套原生语义下按程序选择 Teacher、纯神经、因子化随机、Teacher 前缀接神经。神经及随机每个 Run 最多发起 16 次独立生成机会，随机策略只使用静态类型域。对于混合轨迹，按实际签发者分别累计正例。非 Teacher 轨迹需独立复现每个原生发布、回执、终图及逐请求归因。Teacher 轨迹需复现所提议的具名请求和完整原生终图。生成的证据仅用于离线训练。收集器没有更新任何权重。

冻结神经行为来自宽度 64、两层、200,001 参数的 500K 曝光模型。权重 SHA-256 为 `43dccfdcd9d0557c900a470e64dfb72c807308ee01cf5c56e19018e31793db50`。数据采集阶段的优化器曝光、优化步数和训练时间均为零。

## 第一片持续生产记录

2026-11-28 的 `shard-00000018.zip` 包含 64 个新的训练程序。此片在 121.42 秒内记录 236,043 枚原生实际签发的完整请求，获得 177,549 枚严格正例，比例为 75.22%，吞吐为 1,462 枚严格正例每秒。压缩文件为 8,733,172 字节，文件系统实际分配 9 MiB。按这一片外推，十亿约需 7.9 天、49.5 GiB 已分配空间。该外推受程序结构、分片大小、机器负载及剩余磁盘空间影响。采集不需要 GPU。

截至该片关闭，累积 648,124 次签发、584,008 枚轨迹正例、199,414 枚严格正例、834 个有签发的发布窗口、240 个程序和 77 个归一化目录。严格正例由 Teacher 签发 199,169 枚、冻结神经策略签发 228 枚、因子化随机签发 17 枚。384,594 枚旧页晚位置还缺少各自的独立首签核验。当前主要产出集中于 Teacher；随后的学习实验应按程序、结构和行为来源分析。当前累计量见实时进度文件。

## 启动与验收

从本文件所在目录运行。单写入者使用内核文件锁。完成的分片有连续的程序区间、CRC 和逐世界 SHA-256，写完并校验后才原子发布。中断时，下一次启动从最后一个已提交分片继续生成。默认单个低优先级 CPU 进程。剩余空间降到 24 GiB 时停止，所有权重和已有分片保留。独立会话可在关闭终端后继续运行。机器重启或卷重新挂载后可用同一命令恢复。

```sh
sh billion_cell_run.sh start
```

以下命令只读，可随时检查，无需启动新进程进行训练。

```sh
corpus='/Volumes/Extreme SSD/eggfuse-experiments/billion-cell-corpus'
cat "$corpus/progress.json"
ps -p "$(cat "$corpus/producer.pid")" -o pid,ppid,etime,pcpu,state,comm
tail -3 "$corpus/producer-live.log"
tail -12 "$corpus/producer-errors.log"
```

原生分叉和模型兼容性验证可单独复现。检查冻结权重时，读取器支持按全局严格正例编号从多个分片批量选择未经改写的状态与标签。

```sh
. ./experiment_storage.sh
corpus="$ARTIFACT_ROOT/billion-cell-corpus"
export TMPDIR="$corpus/scratch" PYTHONDONTWRITEBYTECODE=1
/tmp/prefix-ml/bin/python billion_cell_verify.py "$corpus" \
  --runtime /tmp/cost-audit-build/release/examples/cell_token_replay
/tmp/prefix-ml/bin/python billion_cell_test.py "$corpus" \
  "$ARTIFACT_ROOT/conditional-value/continuation-exposure/relcell-d64-l2-ce-b16-s71-nall-t500000/weights-500000.pt"
```

训练读取器 `billion_cell_dataset.ShardDataset(root).batch(indices)` 返回逐样本的程序摘要、World、真实公开状态和严格正例。只有已提交分片进入索引。读取时验证所访问成员的 SHA-256，保留实际具名引用和版本。采集工作不会将 Teacher 或后续回执注入在线神经生成。
