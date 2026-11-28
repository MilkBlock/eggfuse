# 八规则 RipSat Reasoning Scaling

| 分区 | Uin | Uout | ER | DEPTH（已知） | 深度 Unknown |
|---|---:|---:|---:|---:|---:|
| 训练前 1K | 1,000 | 1,000 | 2.443× | 3.306 | 496 |
| 训练前 10K | 10,000 | 10,000 | 2.487× | 3.476 | 5,248 |
| 完整训练 100K | 100,000 | 100,000 | 2.519× | 3.694 | 55,594 |
| 新测试 | 160 | 160 | 2.432× | 3.128 | 82 |
| 深图留出 | 64 | 64 | 3.024× | 8.719 | 0 |
| 微分与积分混合结构 | 48 | 48 | 2.676× | 3.750 | 28 |

## 合法窗口与 49 条关闭轨迹

旧测试预算 64 的两枚训练种子 × 两枚生成种子 × 96 个初图有 384 条轨迹，计时重复只算一次。49 条的签发请求、原生回执与原始终图重放一致，最后一轮原生 changed=false 且有效原子操作为零。源 saturate 调度仅在该次迭代发生变更时再次开放窗口。未饱和是离线与 egglog 完整参考终图逐项比较得到的诊断。

逐前缀原生分叉发现 23 条在最后一个窗口单独签发某个已具名请求就能产生新贡献。其余 26 条在更早的窗口均找到了具体见证。保留该窗口原请求，追加某枚请求后，原生确实执行了新增操作，固定边界的终图也随之改变。这证明存在更早的遗漏，未证明补一次就能补全整图。离线核验请求从未进入在线提案。

从原本失败的 49 个窗口的同一公开帧和原始 8 槽历史继续神经采样。两枚新的分叉种子下，追加 8 槽时 14/98 个分叉恢复正贡献，涉及 8/49 条原轨迹；追加 24 槽时为 18/98，涉及 12/49 条。它们分别多付了 387 和 1,103 枚请求。这是根据失败事后选择的对照。

下表则在全部 384 条轨迹中事先固定窗口容量，END 仍由原模型选择，两次发布之间按每 4 槽读取草稿。在全部结果中，只对同窗口完全相同具名请求取首次。原生发布、规则水位和调度保持一致。

| 每窗提案容量 | 整图饱和 | 未饱和调度关闭 | 未饱和耗尽预算 | 提前 END | Coverage | 平均实付 | EPT |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 8 | 84.11% | 12.76% | 0% | 3.13% | 95.21% | 12.33 | 0.797 |
| 16 | 89.32% | 8.07% | 0% | 2.60% | 95.96% | 24.21 | 0.410 |
| 32 | 83.07% | 7.81% | 7.55% | 1.56% | 95.18% | 37.35 | 0.263 |

16 槽在两枚旧权重上均改善饱和率，平均实付接近翻倍。32 槽在较早窗口花掉更多预算。以下 Scaling 统一使用 8 槽，付费上限 16、64，生成种子 193、307。

## 语料、模型与计量

生成器组合 Diff、Integral、加、减、乘、正弦与余弦，允许共享子图、嵌套侧支及初始已饱和入口。扩大到最多 32 个初始 e-node；训练集每图有 0 至 4 条不同规则实际贡献。数据来自同一生成族。持出整个结构，初图、终图的去重忽略地址及边界名字，保留有序端口、字面量和等价类。验收运行对具体边界身份固定。另隔离上一轮全部 928 个入口及终图。

原生 Teacher 饱和后保留具名请求。具名请求重放必须同时复现每一轮 changed、原子贡献和终图；多请求窗口对正例单独分叉核验。在执行后的真实终态才监督 END。每图的初态及终态还独立调用 egglog 比较。100K 包含 649,504 个决策窗口、784,678 个不同的状态 × 完整目标。持久化来源索引逐图恢复了全部初始结构，对 200 个分片首图额外重放，核对了终图及公开字段。六个候选的默认 egglog 导出缺少行，提高导出行上限后均与原生相同；这六个候选未计入训练数字。深度缺证的版本变化和转发单列 Unknown。八条规则的正例数与分区明细见数据卡。

模型从头训练，扩大全部表/字段嵌入、注意力宽度、层数、FFN、历史读出和父指针宽度。字段维度为 d/4，FFN 为 2d。16/64 是实际付费上限；自主 END 或源调度允许提前结束。普通 CE 对同一窗口未提案的已核验完整目标取平均，END 只在无待签发草稿时可选。训练种子 71 与 113 各自固定初始权重和采样种子。同一训练种子的参数曲线使用相同训练数据、顺序和随机子集。Batch 上限 128 个状态，AdamW 学习率 0.0005、梯度裁剪 1.0，全模型端到端反向。日志每 10K 实际完整目标曝光采集一次。END 单独计数。500K 是每个模型的完整目标曝光下限。

整图饱和率按初图等权；Coverage 为实际新增参考行占应新增参考行之比；EPT、EPS 的分子由原生账本记录有效操作。EPS 包括完整公开帧处理、神经推理、采样、跨进程通信以及重新执行具名请求前缀。所有推理使用两线程 CPU。正式同状态计时对预定随机抽取的 32 个留出图交替运行两轮；完整测试流另保留带并发训练及数据作业的实测墙钟。计时子集涉及的实例数和结果与全测试分开报告。

## 原生执行与 Scaling 曲线

14 个模型合计 7,001,042 次完整 Cell 曝光和 1,466,308 次单列 END 曝光，各自训练墙钟合计 84.93 分钟（部分并行）。[SwanLab 训练曲线](http://127.0.0.1:5092/experiment/935) · [原生预算曲线](http://127.0.0.1:5092/experiment/947)

普通测试 160 个独立初图，每个模型评估两个生成种子。表中两列饱和率分别对应训练种子 71、113；其余指标取种子 71。Coverage、EPT、退出比例来自完整测试。最后一列为单独交替计时面板的 EPS。随机与不放回基线采用相同的公开候选域、付费上限、初图和原生验收。

| 全模型参数 | d / 层 / heads | 自主饱和 71 | 自主饱和 113 | 固定生成饱和 71 | Coverage | EPT | 平均实付 | 提前 END | 未饱和关闭 | 配对面板 EPS |
|---:|:---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 19,689 | 32 / 1 / 4 | 34.06% | 38.75% | 48.75% | 57.01% | 0.553 | 18.27 | 25.00% | 40.31% | 1,092.6 |
| 101,001 | 64 / 2 / 4 | 83.75% | 79.69% | 89.69% | 96.24% | 0.844 | 20.39 | 7.81% | 8.12% | 1,005.9 |
| 1,134,537 | 192 / 3 / 6 | 90.00% | 90.31% | 97.19% | 96.89% | 0.912 | 19.03 | 7.81% | 2.19% | 765.7 |
| 10,002,441 | 512 / 4 / 8 | 76.56% | 75.31% | 89.69% | 89.79% | 0.936 | 17.18 | 16.88% | 6.56% | 257.7 |

[六幅 Scaling 曲线（PNG）](</Volumes/Extreme SSD/eggfuse-experiments/ripsat-reasoning-scaling-v1/reasoning-curves.png>) · [完整测试与所有基线](reasoning-native.csv) · [训练与生成种子明细](reasoning-native-seeds.csv) · [交替配对计时](reasoning-timing.csv)

两枚训练种子下，10M 相对 1.13M 的自主整图饱和分别减少 13.44、15.00 个百分点。按结构配对的 95% bootstrap 区间分别为 [−18.13, −9.38]、[−20.94, −9.38] 个百分点。在 32 图计时面板中，86 对运行两者均得到精确终图，10M 的墙钟中位数为 1.13M 的 3.14 倍。扩大容量同时改变了宽度、层数、头数；本轮固定了学习率和曝光，所以还不能定位 10M 退化的单一原因。[同终图计时](reasoning-common-time.csv)

固定 500K 完整目标曝光和训练种子 71，比较嵌套语料。100K 语料的训练实际访问 487,040 个窗口、500,068 个不同完整目标；10K 语料访问全部 61,848 个窗口。增加输入带来更多首次曝光，也相应减少了每个目标的重复学习次数。

| 参数 | 训练 Uin | 自主饱和 | 固定生成饱和 | 自主 Coverage | 提前 END | 未饱和关闭 | 自主 EPT |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 20k | 1,000 | 37.19% | 49.06% | 57.62% | 21.56% | 40.94% | 0.561 |
| 20k | 10,000 | 34.06% | 48.75% | 57.01% | 25.00% | 40.31% | 0.553 |
| 20k | 100,000 | 36.88% | 43.75% | 63.30% | 19.38% | 43.12% | 0.545 |
| 1m | 10,000 | 90.00% | 97.19% | 96.89% | 7.81% | 2.19% | 0.912 |
| 1m | 100,000 | 86.56% | 97.19% | 96.19% | 11.88% | 1.56% | 0.897 |

100K 相比 10K 的自主饱和差为 −3.44 个百分点，配对区间 [−7.19, 0.00]。本轮 1.13M 参数模型在 10K 和 100K 上的固定生成饱和相同；扩大语料后，提前 END 增多，未饱和源关闭减少。这是固定曝光时数据分布和重复学习共同变化的结果。按图配对的 bootstrap 区间只度量这批测试结构的抽样变异，两次生成不算两个独立初图。

| 基线 | 训练图数 | 付费上限 | 整图饱和 | Coverage | 平均实付 | EPT |
|:---|---:|---:|---:|---:|---:|---:|
| factorized-random / factorized-random | 0 | 16 | 10.00% | 0.31% | 8.10 | 0.007 |
| factorized-random / factorized-random | 0 | 64 | 10.00% | 0.31% | 8.10 | 0.007 |
| 20k-u10000-historical-s71 / historical-first | 10,000 | 16 | 36.25% | 54.51% | 13.05 | 0.739 |
| 20k-u10000-historical-s71 / historical-first | 10,000 | 64 | 42.19% | 61.39% | 17.51 | 0.623 |
| 20k-u10000-historical-s71 / historical-wor | 10,000 | 16 | 16.88% | 38.89% | 15.15 | 0.450 |
| 20k-u10000-historical-s71 / historical-wor | 10,000 | 64 | 68.12% | 78.29% | 38.25 | 0.365 |
| prior-historical-71 / historical-wor | 768 | 16 | 16.88% | 26.80% | 13.62 | 0.346 |
| prior-historical-71 / historical-wor | 768 | 64 | 47.19% | 43.69% | 26.98 | 0.291 |
| prior-historical-113 / historical-wor | 768 | 16 | 16.88% | 25.77% | 13.50 | 0.336 |
| prior-historical-113 / historical-wor | 768 | 64 | 43.75% | 40.71% | 26.00 | 0.281 |

160 个初图中的 16 个初始已经饱和，因此要同时看新行 Coverage。历史不放回在同一已选前缀的条件分布中扣除已采样的完整请求，再继续由网络采样。合并只比较完整具名请求，发布后清空。正式推理只能读取公开端口和自己本窗的提案历史。参考图、深度、Teacher 绑定和剩余工作量全部用于离线训练或诊断。

## 浅训深测

64 个独立挑战图按已证实深度抽取，7、8、9、≥10 各 16 个，最大为 12。这 64 个初图和闭包都与原训练、验证、测试及历史语料结构隔离。每个图用两个生成种子。在两种浅训规模中，训练都见过全部八条规则，也见过挑战图上每一种有效规则组合。

| 训练语料 | 参数 | 已见深度 2–3 的新图 | DEPTH 7–12 挑战成功次数 / 128 |
|---|---:|---:|---:|
| 1K，已证实 DEPTH≤3 | 19,689 | 53/62 | 0 |
| 1K，混合深度 | 19,689 | 35/62 | 9 |
| 10K，已证实 DEPTH≤3 | 101,001 | 62/62 | 0 |
| 10K，混合深度 | 101,001 | 60/62 | 97 |
| 10K，混合深度 | 1,134,537 | 61/62 | 107 |
| 10K，混合深度 | 10,002,441 | 59/62 | 64 |

每一对浅、混模型的参数、训练种子、设备、完整目标曝光下限及训练图数均配平；浅训只接纳深度可认证的图。因此具体规则频率、每图有效目标数、合并/版本状态也发生变化。10.1 万参数浅训能解全部受检的 DEPTH 2–3 图；DEPTH 4 为 24/34，DEPTH 5 为 2/10，DEPTH 6 为 1/6。该分布中的浅层成功没有外推到长链。主测试按已有 DEPTH 逐值保留样本数，Unknown 不并入浅层。

## 跨微分与积分的规则组合

另锁定 48 个在同一图中同时使用 Diff 和 Integral 的初图，每个组有 16 个图，实际触发的不同规则数分别为 2–4、5–6、7–8。部分图把积分放入待微分的子项，另一部分图并列两种计算。训练生成族中，单图最多由四种规则产生新增贡献。这项测试改变了结构及局部计算分布。

付费上限 64，在 5–6 与 7–8 两组，种子 71 的四档模型自主饱和均为 0/32；2–4 规则组从小到大分别为 0/32、3/32、6/32、8/32。1.13M 参数在整组 48 图的新增行 Coverage 达 59.07%，仅 6/96 条轨迹达到完整终图。1.13M 和 10M 的自主轨迹都没有耗尽 64 枚上限。在普通留出的增长没有可靠迁移到这种跨家族计算。组内图形、可见域和依赖均随构造变化，不能将差距单独归因于规则数。

[组合与长链曲线](</Volumes/Extreme SSD/eggfuse-experiments/ripsat-reasoning-scaling-v1/transfer-curves.png>) · [规则组合明细](reasoning-composition.csv)

## 训练账本

下表的参数量均在完整目标/END 反向路径中观测到。梯度连通按参数张量计算；同一参数张量内允许某些行梯度为零。训练秒包含定期验证和同步，不含构造原生语料或后续执行计时。训练计数为实际完成整批后的数值。

| 模型 | 参数 | 实际状态 / 不同目标 | Cell 曝光 | END 曝光 | 更新 | 训练秒 | Cell/s | 验证 CE | 设备 |
|:---|---:|---:|---:|---:|---:|---:|---:|---:|:---|
| 100k-u10000-s113 | 101,001 | 61,848 / 73,616 | 500,088 | 79,707 | 3,856 | 431.2 | 1,160 | 0.685 | cpu |
| 100k-u10000-s71 | 101,001 | 61,848 / 73,619 | 500,066 | 79,708 | 3,857 | 239.1 | 2,091 | 0.600 | mps |
| 100k-u10000-shallow-s113 | 101,001 | 23,785 / 18,831 | 500,078 | 306,453 | 5,700 | 91.6 | 5,460 | 8.359 | cpu |
| 10m-u10000-s113 | 10,002,441 | 61,848 / 73,616 | 500,088 | 79,707 | 3,856 | 1687.7 | 296 | 0.545 | cpu |
| 10m-u10000-s71 | 10,002,441 | 61,848 / 73,619 | 500,066 | 79,708 | 3,857 | 766.0 | 653 | 0.596 | mps |
| 1m-u10000-s113 | 1,134,537 | 61,848 / 73,616 | 500,088 | 79,707 | 3,856 | 539.6 | 927 | 0.391 | cpu |
| 1m-u10000-s71 | 1,134,537 | 61,848 / 73,619 | 500,066 | 79,708 | 3,857 | 307.0 | 1,629 | 0.349 | mps |
| 1m-u100000-s71 | 1,134,537 | 487,040 / 500,068 | 500,068 | 74,929 | 3,805 | 275.6 | 1,814 | 0.400 | mps |
| 20k-u1000-s71 | 19,689 | 5,940 / 7,019 | 500,085 | 83,633 | 3,931 | 106.4 | 4,700 | 1.570 | cpu |
| 20k-u1000-shallow-s71 | 19,689 | 2,481 / 1,982 | 500,004 | 288,704 | 5,775 | 120.5 | 4,148 | 13.673 | cpu |
| 20k-u10000-historical-s71 | 19,656 | 51,848 / 73,619 | 500,123 | 0 | 2,757 | 124.4 | 4,019 | 1.790 | cpu |
| 20k-u10000-s113 | 19,689 | 61,848 / 73,616 | 500,088 | 79,707 | 3,856 | 222.9 | 2,244 | 1.639 | cpu |
| 20k-u10000-s71 | 19,689 | 61,848 / 73,619 | 500,066 | 79,708 | 3,857 | 113.3 | 4,413 | 1.530 | cpu |
| 20k-u100000-s71 | 19,689 | 487,040 / 500,068 | 500,068 | 74,929 | 3,805 | 70.7 | 7,075 | 1.549 | cpu |

1M 与 10M 的第二枚训练种子使用 CPU，第一枚使用 Metal。设备与训练种子没有单独解耦，因此按种子逐项报告。初期 macOS Metal 编译器在系统盘留下了仅含空目录的进程临时缓存。后续 Metal 运行在导入 PyTorch 之前将进程专属临时目录指向外置卷，已实测该进程的编译目录位于外置盘。原生测量均在 CPU 上完成。

[训练计数与 CE](reasoning-training.csv) · [结构复杂度分组](reasoning-complexity.csv) · [已知 DEPTH 与 Unknown](reasoning-depth.csv) · [深图挑战](reasoning-deep.csv) · [按结构配对的不确定区间](reasoning-paired.json)

## 复现

OLD 指向上一轮 ripsat-calculus-end-v1，ROOT 指向新的外置输出目录。CPU 为 PyTorch Python，AUDIT 为 python-igraph Python，PLOT 为 Matplotlib Python。SWAN 指向现有 cell_dashboard.py，SWAN_PY 使用本机 cell-tracking 环境。按 [worker 构建说明](CORPUS.md) 用当前 corpus_worker.rs 与提供 audit_next_named_run 的研究 Runtime 构建 WORKER。此次研究 Runtime 的基础提交为 2391d212。TMPDIR、XDG_CACHE_HOME、CELL_SWANLOG、MPLCONFIGDIR 和 Cargo target 均指向外置盘。[数据与权重](</Volumes/Extreme SSD/eggfuse-experiments/ripsat-reasoning-scaling-v1>) · [语料首页](</Volumes/Extreme SSD/eggfuse-experiments/ripsat-reasoning-scaling-v1/data/README.md>)

从本目录在新的 ROOT 中执行。预算默认为 16 和 64，生成种子为 193 和 307。每 10K 曝光记录验证 CE；正式原生预算曲线使用最终权重。八规则微积分模型的动作词表不支持 loopfact。

```sh
mkdir -p "$ROOT"
"$AUDIT" reasoning_close.py "$OLD" "$ROOT" "$WORKER"
"$CPU" reasoning_fork.py "$OLD" "$ROOT" "$WORKER"
"$CPU" reasoning_eval.py "$ROOT" "$OLD" "$WORKER" --models prior-subset-end-71 prior-subset-end-113 --old-suite --budgets 64
"$AUDIT" reasoning_corpus.py "$OLD" "$ROOT" "$WORKER" --jobs 8 --train 100000
"$AUDIT" reasoning_origins.py "$ROOT" "$WORKER"
"$AUDIT" reasoning_challenge.py "$ROOT" "$OLD" "$WORKER"
"$AUDIT" reasoning_challenge.py "$ROOT" "$OLD" "$WORKER" --composition
"$AUDIT" reasoning_integrity.py "$ROOT" "$OLD" "$WORKER"

for seed in 71 113; do
  for size in 20k 100k 1m 10m; do
    device=mps
    if [ "$size" = 20k ] || [ "$seed" = 113 ]; then device=cpu; fi
    "$CPU" reasoning_fit.py "$ROOT" "$SWAN" "$size" 10000 --seed "$seed" --device "$device"
  done
done
for worlds in 1000 100000; do
  "$CPU" reasoning_fit.py "$ROOT" "$SWAN" 20k "$worlds"
done
"$CPU" reasoning_fit.py "$ROOT" "$SWAN" 20k 1000 --shallow
"$CPU" reasoning_fit.py "$ROOT" "$SWAN" 100k 10000 --shallow --seed 113
"$CPU" reasoning_fit.py "$ROOT" "$SWAN" 1m 100000 --device mps
"$CPU" reasoning_fit.py "$ROOT" "$SWAN" 20k 10000 --historical

for weights in "$ROOT"/*/training.json; do
  model=$(basename "$(dirname "$weights")")
  "$CPU" reasoning_eval.py "$ROOT" "$OLD" "$WORKER" --models "$model"
done
"$CPU" reasoning_eval.py "$ROOT" "$OLD" "$WORKER" --models prior-historical-71 prior-historical-113 factorized-random
"$CPU" reasoning_eval.py "$ROOT" "$OLD" "$WORKER" --models 20k-u1000-shallow-s71 20k-u1000-s71 20k-u10000-s71 10m-u10000-s71 --deep --budgets 64
"$CPU" reasoning_eval.py "$ROOT" "$OLD" "$WORKER" --models 100k-u10000-shallow-s113 100k-u10000-s113 1m-u10000-s71 --deep --budgets 64
"$CPU" reasoning_eval.py "$ROOT" "$OLD" "$WORKER" --models 20k-u10000-s71 100k-u10000-s71 1m-u10000-s71 10m-u10000-s71 20k-u10000-historical-s71 --timing-worlds 32 --budgets 64 --trials 2
for m in 1m-u100000-s71 1m-u10000-s113 10m-u10000-s113; do
  "$CPU" reasoning_eval.py "$ROOT" "$OLD" "$WORKER" --models "$m" --deep --budgets 64
done
"$CPU" reasoning_eval.py "$ROOT" "$OLD" "$WORKER" --models 100k-u10000-s71 20k-u10000-historical-s71 factorized-random --deep --budgets 64
"$CPU" reasoning_eval.py "$ROOT" "$OLD" "$WORKER" --models 20k-u10000-s71 100k-u10000-s71 1m-u10000-s71 10m-u10000-s71 --composition --budgets 64
"$CPU" reasoning_eval.py "$ROOT" "$OLD" "$WORKER" --models 20k-u10000-historical-s71 factorized-random --composition --budgets 64
for group in native deep-native composition-native old-window paired-time; do
  "$AUDIT" calculus_score.py "$ROOT/$group" --trajectory-ledger
done
"$AUDIT" reasoning_depth_audit.py "$ROOT"
"$PLOT" reasoning_analysis.py "$ROOT"
"$SWAN_PY" reasoning_dashboard.py "$ROOT" "$SWAN" "$CELL_SWANLOG"
"$CPU" -m unittest -q test_reasoning_scaling test_calculus_completion test_subset_completion test_repeat_sampling
"$AUDIT" -m unittest -q test_calculus_scoring test_corpus_graphs test_pattern_preview
```
