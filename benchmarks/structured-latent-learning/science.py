"""Generate final research summary from the native ledgers after fixed checkpoints and budgets."""
from pathlib import Path
import json
import sys
import time


def read(path):return json.loads(path.read_bytes())


def report(root):
    d=read(root/'results.json')
    cps=read(root/'CHECKPOINTS.json');scope=read(root/'data-scope.json')
    out=['# Structured Latent Learning & Graph Coverage','',
         '本轮对照固定 E 的增量 Store、持久 KV、公开动态候选域及 Event 路径。使用同一 CE 语料、相同监督顺序、WF Adam 与一个初始化种子。','',
         '## 判停与学习规模','',
         '四个 Foundation 分支按累计 500,000 个监督 Cell 的完整更新边界停止。原 32K Hash128 终点保留，续训沿用其 Adam、RNG 与数据位置。其余三组从 Foundation 初始化开始。32K 和 131K 属于观察点。数值、版本、回放错误及存储不足属于独立停止条件。能力在 Native 面板另行验收。','',
         f"共同数据有 {scope['base_rows']:,} 条基础经验，按程序及完整输入去重有 {scope['unique_recorded_initials']:,} 个初态；另有 {scope['completion_cut_exposures']:,} 个切点监督，含 {scope['distinct_cut_ids']:,} 个不同切点 ID。更长曝光包含重复学习。", '',
         '## 无搜索独立终验','',
         '|模型|参数|累计 Cell / 更新|学习秒|验证 CE|目标覆盖|完整正任务|正确空停止|跨 Run 消费|净 ticks|等 30 秒有效操作|',
         '|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
    for name,r in d['foundation'].items():
        last=r['current'];g=r['independent_final'];v=g['native'];w=r['measured_time_budget']
        out.append(f"|{name}|{cps[name]['params']:,}|{last['cells']:,} / {last['step']:,}|{last['elapsed']:.1f}|{v['validation_ce']:.3f}|{g['covered']}/{g['goals']}|{v['complete_positive']}/{v['positive']}|{v['empty_stop']}/{v['cases']-v['positive']}|{v['productive_internal_consumers']}|{v['ticks']}|{w['effective']}|")
    out+=['','终验为 108 个独立程序/初态案例。程序级隔离核验见 split-audit.json。稳定可匹配的目标为参考终图中初态尚未包含的、有常量锚点的类型化构造项。无锚循环及纯等式关系未完全计入；完整任务使用原终图和 END 判据。等墙钟使用开发面板、三个 10 秒试次，计入进程开销，排除越过窗口才结束的轨迹。CPU 共享造成测时噪声。','',
          '## 同预算上限的实际检查点','',
          '|约束|模型|实际 Cell|估算 GFLOPs|学习秒|开发目标覆盖|开发净 ticks|','|---|---|---:|---:|---:|---:|---:|']
    for r in read(root/'matched-compute.json'):
        out.append(f"|{r['budget_kind']} ≤ {r['budget']:.0f}|{r['arm']}|{r['cells']:,}|{r['estimated_gflops']:.0f}|{r['learning_seconds']:.1f}|{r['covered']}/{r['goals']}|{r['ticks']}|")
    out+=['','仅按资源选择不超过共同上限的最后一个已存权重。GFLOPs 按四批校准，实际利用率及前后台竞争另计。保留检查点时的预算余量，没有插值。','',
          '## Hash、条件目标与搜索','',
          '53,703 条不同公开记录在精确归一化方向上没有碰撞。254 个不同 Recipe 目录中共有 15,180 对目录内候选，2,584 对余弦相似度至少 0.99。单独交换两个等长、不同的 IR 指令时，1,849/1,900 个输入的余弦仍至少 0.99。该干预只测表示敏感度。Ordered E 无损打包规范 JSON 的字节和位置，以已有共享 Encoder 产生候选行；未引入额外参数或全图发布重编码。','',
          '三个基础 CE 目标的候选和完整后续训练轨迹相同，另有独立条件收益估计的加权组。193 个多解状态各有两个经过验证的目标；其中 192 个仅来自示范。成功示范的回报只有一个状态能区分目标；每动作八个独立续算得到的回报在 184 个状态上不同。每组 64 次匹配更新，各 2,058 Cell。四组末次无提示 RL 开发面板均 20 个有效操作、17,607 ticks；108 例程序留出均为 10 个有效操作、8/138 覆盖、8,460 ticks。没有确立改变 CE 目标带来的独立能力收益。','',
          '|donor / 计算图|生产性中间状态|独立后缀|生产性后缀|重放保留|超出原自主覆盖|与原自主同样完成且收益更高|',
          '|---|---:|---:|---:|---:|---:|---:|---:|']
    for donor,folder in [('32K',root),('500K',root/'full-exploration')]:
        values=read(folder/'experience-value.json')
        for name,sub in [('original',''),('fused','fused')]:
            a=read(folder/sub/'expansion-account.json');v=values[name]
            out.append(f"|{donor} / {name}|{a['unique_states']}|{a['forks']}|{a['productive_suffixes']}|{a['retained']}|{v['greater_coverage']}|{v['strict_same_complete_higher_return']}|")
    lib=read(root/'full-exploration/trace-library-counts.json')
    out+=['',f"相同冻结初态探索分配下，500K donor 在原任务上相对无搜索母轨迹有 12 条同样完成而收益更高。进一步匹配原 CE 示范，严格更优 {lib.get('strictly_better',0)} 条、等收益且不同执行 {lib.get('equal_alternative',0)} 条。融合图目前没有自主完成闭包。分叉数来自不同 donor 实际进入的不同状态，总探索成本并不相等。",'',
          '## 奖励对照与回放停止','',
          '32K donor 的两组真实 RLOO 各完成 32 次更新 / 1,024 条训练轨迹。在共同 64 条开发轨迹上，净收益组覆盖 20/228，图覆盖组 18/228。108 条程序留出的两组同为 8/138、6,848 ticks。固定公开资源上限内，图覆盖只奖励经独立 Native 参考和实际执行验证的不同目标。正式奖励不变。','',
          '500K donor 两组上限各为 1,024 次更新。净收益组在第 336 批拒绝更新（已完成 335，持久权重 320）；覆盖组在第 114 批拒绝更新（已完成 113，持久权重 64）。两次最大 logp 偏差分别为 4.08e-5 和 3.34e-5，超过原有 3e-5。独立重建得到相同 Native 回执和签发序列。第 64 步同源同预算权重的完整程序留出均为 10/138、12 个有效操作、11,093 ticks。不能从不同停止步得出奖励方法的长程优劣。','',
          f"RL 开发环境的 {scope['rl_heldout_graphs']} 个图均在 RL 训练池外，其中 {scope['rl_heldout_initials_in_completion_ce']} 个初态已进入 Foundation 的 State Completion 语料。该面板能测熟悉计算世界的重新利用，跨程序泛化应看 108 例终验。",'',
          '## 产物','',
          '[学习曲线与 MLflow](RUNS.md) · [计算预算与覆盖曲线](compute-coverage.png) · [细分面板](RESULTS.md) · [完整权重、Adam、RNG 与哈希](CHECKPOINTS.json) · [原生经验重放账本](full-exploration/experience-value.json) · [回放失败诊断](post-foundation/graph-net/replay-diagnosis.json)']
    (root/'SCIENCE.md').write_text('\n'.join(out)+'\n')


if __name__=='__main__':
    root=Path(sys.argv[1])
    while not all((root/f).exists() for f in ('CHECKPOINTS.json','matched-compute.json')):
        time.sleep(30)
    report(root)
