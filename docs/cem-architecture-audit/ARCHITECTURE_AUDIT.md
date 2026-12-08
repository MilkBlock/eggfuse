# CEM / EggFuse 实际架构审计

**版本命名**　采用高吞吐 Latent Delta Runtime 的新研究主线定名为 **CEM v2**。下文沿用审计时的提交、ABI 和模型变体名称，以便复现。

**审计边界**　2026-12-08，本机已挂载的研究卷。核对 Git 对象、Python/Rust 实现、实际 checkpoint 和逐批账本。只读加载权重；在 4 个相同样本上各做一次 A/E 前向和反向，另从原正常初态、用原随机种子重新采样了一条 E 轨迹。优化器更新数为零。文中 P、W、F、V、M 等引用键对应文末的绝对路径、行号与提交。每个已索引函数的起止行和文件内容 SHA-256 均可在 [源码索引](architecture-variants.json) 查找。

## 1　先选执行入口

**当前有三份不能相互代用的答案。** 发布的 CEM v1.1 集成入口运行 Snapshot 系列策略。最新核验的冻结 CPU 实验入口运行 Latent Delta，并由调用者选择 Event 模式。已完成的 E 大批 RLOO 又有自己的采样适配器和可微回放实现。没有找到把后两者设为生产默认的发布证据。实际某台生产服务此刻装载了哪个权重，没有部署清单可证。本机同时存在多个独立工作树。

|用途|实际入口与版本|已验收的范围|
|---|---|---|
|稳定集成|P `61af565`，`cem_v11.__main__.COMMANDS` 分派至 flow、native256、各项验收；adapters 按配置恢复 Foundation、普通 RL 或探索协议|v4.1 核心、Snapshot、公开 ABI；旧 Thinking 兼容配置与普通完整域配置要分别看|
|Width Foundation|W 的 `foundation_scratch.fresh` 实际构造 main、CandidateHead、other；128/256，种子 71、113 有训练终点|完整 Foundation 宽度学习。另有 I 的五种宽度 **base-v4.1** CPU/MPS 成本实验，模型范围不同|
|循环研究|R `7fd08cb`，`recursion_train.state`、`recursion_ce.migrate`|共享 D1-R4 与独立 D4-R1 已训练；命名 A/B/C 在这个分支指深度，在 Foundation 指输入架构|
|Delta V1 / V2|独立工作树 `0d99fbf` / `cab562a`|发布、跨 Run 历史、分叉见证；V2 增加页、编译切点和早期 C 的真实 RLOO。可选旧执行器仍用于参照|
|V3 与后续 CPU 冻结执行|V3 `501e1a7`，协作式 Native `c220ad2`，结果归档 `48879f3`，共享不可变程序 `e862696`，帧解码与文本缓存 `02311c1`|最后一个是本次核验的更新实现。使用它需要选择 cohort 入口及原生库；旧的 subprocess、单轨迹 decode 仍可用|
|匹配 A/B/C/D/U/E|F `c379c48`，`latent_foundation_train.train(arm, limit)`|六臂分别完成 32,777 Cell。入口默认通过显式 arm 选择；固定宽度 128|
|Dense CE|D `e231be8`；`dense_learning`、`dense_context.CompiledPrograms`|A 训练明确调用了部分优化；不能把独立 WD 快路径的所有优化计入 A 或 E|
|真实 E RL|M `7fabc0f`，`massive_train.collect/train`、`massive_replay.scores`|确实有每更新 1024 条采样轨迹的实验。这里有 `record_page=True` 等专门适配；单独运行 V 的吞吐脚本不会训练|
|其他 ABI|General Trace、公开版 HOLE/句柄、符号 Fuzzy、可导 HOLE、END Retry、Parallel Lane|有各自实现和部分验收；F 的主对照只接受共同支持的原始 Recipe/REF 轨迹。E 的正常采样没有创建 HOLE 或 BAKE 的分支|

**复核方法。** 参数账本按 checkpoint 严格装载，分开记录注册张量、Adam 实际持有状态的张量及一次实测计算图。大规模数字读取原始 ledger；本文没有重跑大型 benchmark。来源见 P `cem_v11/__main__.py:8`、W `foundation_scratch.py:11`、F `latent_foundation_train.py:19,60,75`、V `latent_native_cohort.py:20`、M `massive_train.py:43,69`。

## 2　Snapshot 的完整 Forward

```mermaid
flowchart LR
  IR[Entry.records / boundary] --> SC[encode_catalogue: SC layout + recipe_encoder]
  Frame[Native public frames] --> Snap[snapshot: edge/numeric/update features]
  Snap --> G[send / scatter_add / gather / receive]
  G --> Global[memory_encoder + sentinel]
  Global --> Port[port_input / key + port_key]
  SC --> Cross[project_cross: common and instruction banks]
  Global --> Cross
  Port --> Input[gather previous token + position + task resources]
  Input --> SA[self attention + norm1]
  SA --> CA[cross attention + norm2]
  Cross --> CA
  CA --> FF[FFN + norm3 + read]
  FF --> S[vocabulary]
  Port --> S
  SC --> Aux[other_encoder / CandidateHead]
  Global --> Aux
  Aux --> S
  S --> Action[public-domain log softmax / select / Native]
```

记宽度为 d、头数 H、批大小 B、公开 Port 数 N、对象等价类编码表行数 O、Recipe 数 R、填充后 IR 长度 L、当前 Token 数 T。128 维对照的 H=4，每头 32，FFN=256，dropout=0。下述形状含批维，单 World 时 B=1。

1. **公开 IR。** `Entry(records,boundary,layout,native_rule,native_layout)` 中 records 为有序五整数记录。第 0 列 opcode、第 1 列 table，其余三列含角色、索引、常数等。三个整数逐位读出各 64 bit。每条指令的输入是 opcode embedding + table embedding + Linear(192,d) + 正弦位置。W 的 SC 实现先用 `structure` 对指定字段作结构编号处理，不能直接以原始常数字节作为最终网络输入。每条 Recipe 在自己的 IR 序列上做一个 Encoder Block，padding 屏蔽；第 0 个指令位置作目录摘要，完整指令行另存。R 条同模板精确 Recipe 默认仍有 R 条序列，可拼成一个矩阵批次；1024 条不等于 1024 次 Python forward，也不等于只算一个模板。Recipe 间没有这里的 self-attention。W `full_lesson/recipe_graph.py:58`，V `ripsat_small_v3/recipe.py:76,85,216`。
2. **对象、行和 Port。** Native 持有符号图、等价类、表行和实际 Effect。策略绑定的地址是 (token,op,version)，与 e-class、Memory 中的下标、字段值各自有不同含义。联合可能改变代表元及多条公开行；Native publication 报告更新、观察字段、退役、规则和回执。行位置有序但只在该视图内有效。神经缓存不能用“值相等”给两个地址换身份。V `Store.publish/ref`、`episode.callback`。
3. **Memory 神经计算。** 每行取五个 link，其对象 code 各取 32 位带符号码，合成 160 维；五个数字字段各取 64 位，另拼 3 个标志，合成 323 维。kind/table embedding、edge·identity、numeric·features 相加，v4.1 可再加三维公开更新特征乘固定 basis。一次 send 生成五个 d 维消息，按对象 index 做 scatter_add，再 gather 回五个位置，经 receive 加回行。追加可见 sentinel 后，对 [B,N+1,d] 运行一次全局 Transformer Encoder。此时旧 Port 表示依赖其他可见行，加入一行就可能改变旧行。输入读回为 contextual row + port_input(identity)，指针 Key 为 key(row) + port_key(identity)。这是一次图传播、一次全局 attention，两者参数独立。W `ripsat_small_v3/model.py:38,105`、`ripsat_small_v4/v41.py:36`。
4. **Decoder 的两种 Cross 内容。** Common bank 是全局 Memory（含 sentinel）拼所有 Recipe 摘要。第二部分是各 Recipe 的逐指令 bank。逐物理层用 cross attention 的 KV 权重投影；绑定阶段按已选 Recipe 读取合法指令。拼接后使用同一组 attention、一个联合 softmax。上一动作输入按 PageView gather，BOS 取 controls[2]；加正弦位置。在 task-resources/1 路径，四项公开计数取 log1p 后乘 [4,d]，加到对应决策输入。句柄分支还把已绑定 Port 表示乘 (1+槽位位置编码) 后按句柄 index_add 到额外 Recipe 摘要，影响随后 Query。W `ripsat_small_v4/model.py:44,66`；P `binding_view.py`；F `cem_v11/task_resources.py:8`。
5. **评分。** 普通域先算 read(hidden)·keys/√d，控制词有共享 delimiter 读出；槽位阶段 FieldPolicy 再利用字段、指令角色、已选父对象和未来角色形成 residual。S2 的五个输入项是 dot、unary、history、past、future。CandidateReadout 以 16 维特征经 16→16→5 的 MLP 产生修正系数；最终返回时扣除已经计入的 dot 和 field_extra，避免重复相加。B2 的另一个 Recipe Encoder 给指令位产生辅助投影，Comparator 还读取公开 Memory 表示。部分路由用 Python 逐 Recipe、逐位或根据已有绑定分支。不能从 `ir_score` 这个名字推断它只含 IR 证据。实际 mask 与 arm 配置有关；历史 typed 路径不同于公开全域主对照。W `full_lesson/field_square_play.py:29`、`scr.py:17,29,90,238`、`s2_ir_route.py`。
6. **执行。** 从可见域的 log_softmax 采样，REF 在消费时检查地址版本，arity 满足后签发确定性 APPLY，Native 验证、执行、记账。Run 结束产生新视图；Snapshot 按 Run 重建 Page 神经上下文。句柄的版本及原槽位约束继续由 Runtime 管理。没有专用 Thinking Decoder 或 Bake 网络。

## 3　Latent Delta E 从数据到指针

```mermaid
flowchart LR
  pub[Native frame / resource record] --> st[Store.publish]
  st --> text[canonical public edits]
  text --> hash[features: signed hash 128]
  hash --> enc[DeltaModel.records: singleton encoder]
  enc --> K[key: candidate row]
  enc --> KV[project_context: cross K/V]
  enc --> diff[old/new linked vectors + public tag]
  pub --> diff
  diff --> E[unified_events: one learned-context query]
  E --> pre[prefill causal decoder]
  KV --> pre
  prev[previous selected row + budget feature] --> pre
  pre --> q[read query]
  K --> scores[grouped complete-domain scoring]
  q --> scores
  scores --> pick[multinomial with private generator]
```

**最重要的区别：B/C/D/U/E 都没有 Snapshot 的 Memory GNN、Global Memory Encoder、独立的逐指令 Recipe bank、FieldPolicy 或 B2。** 它们共用一个单行记录 Encoder、一个主 Decoder、三个 control vectors、read 和 key。复制 donor 的一层 Recipe Encoder、一个 Decoder Block 及三个小模块后，各自成为新模型的参数。F 从同一随机 Foundation 初始化复制；这和从已学会的 donor 做迁移不同。因此 A 与 B 的能力差同时包含表示、参数量、历史和训练域变化。V `cem_v11/latent_delta.py:139` 附近的 `DeltaModel.__init__/records`；F `latent_foundation_train.init`。

```mermaid
flowchart TD
  a[Snapshot recipe IR R x L x 5] --> b[bit features + recipe self-attention per recipe]
  c[Snapshot ports and class links] --> d[scatter/gather then global memory attention]
  b --> g[summary + selectable IR bank]
  d --> h[contextual port key]
  i[Delta canonical recipe or versioned port] --> j[signed hashed text feature]
  j --> k[same shared encoder on length 1]
  k --> l[independent row key and cross KV]
```

**E 的一行与一次发布。** 对 canonical 文本 UTF-8 字节每四字节分块，BLAKE2b 决定 128 桶及正负号，累加后 L2 归一化得到 φ(s)。这是有碰撞的神经特征；精确版本和执行依据保存在符号 Store。对新增或改变的行做 z=Encoder(φ(s)[None,:])[0]；序列长 1，行之间没有自注意力。K=key(z)，[Kc,Vc]=WcrossKV·z+b。新 Recipe 同样取其完整 records/boundary/layout/native IDs 的 canonical 文本；没有在这里调用 Snapshot Recipe Transformer 来逐指令解码。纯计数事件不需要更新 Port。V `latent_delta.features, Store.publish, DeltaModel.records/project_context`。

|分支|Store 行|Event 序列及池化|Self 历史|独立寻址|
|---|---|---|---|---|
|A|全局上下文 Port、Recipe 摘要及逐指令 bank|无 Delta Event|按发布的 Snapshot 路径|完整视图 + 槽位评分|
|B|局部记录 z|0 个位置|跨 Run 保留|可见行|
|C|同 B|1 个 query token 与原始公开记录一起过完整 Encoder；取 query 输出|同 B|同 B|
|D|同 B|4 个 query，各自加固定 slot 特征，和记录共做 self-attention|多出 4 个因果位置/事件组|同 B|
|U|同 B|1 个 query，输入改为链接的旧/新行内容及标签，仍做记录间 self-attention|同 B|同 B|
|E|同 B|同 U 的输入，改为只算 1 个 query 对所有记录的 attention|同 B|同 B|

C/D 与 Store **共用同一 Encoder 参数**，但原始 Event 输入另算一次，行向量没有直接复用。U/E 复用已算出的内容向量；C→U 也改变元数据表达，U→E 才是固定内容表达的聚合消融。上述五个 Delta 臂均 364,672 参数。Foundation 的共同监督中没有 HOLE、动态注册或结构 Fuzzy 的正样本。来源 F `latent_foundation_train.MODES`、V `DeltaModel.events`、`latent_cache_v3.unified_events:53`。

```mermaid
flowchart LR
  A[Native paid page or local paid meter] --> B[ordered public records]
  B --> C[Store.publish validate version / retire]
  C --> D[re-encode touched rows]
  D --> E[Writer.publish touched cross pages]
  D --> F[old and new content]
  B --> G[tag feature]
  F --> H[delta row vector]
  G --> H
  H --> I[one query attends records]
  I --> J[append environment position to causal decoder]
```

对链接的修改 i，rᵢ=φ(tagᵢ)−zoldᵢ+znewᵢ，缺项为零；retirement、update、observed_fields、Recipe 各自的公开身份进入标签。未链接记录用原记录的 φ。令 u=controls[2]+φ("event slot 0")。按每个头计算 softmax((uWq)(rWk)ᵀ/√32)·rWv；输出投影后 y=LN(u+attention)，e=LN(y+W₂ ReLU(W₁y+b₁)+b₂)。使用同一 record Encoder 的 attention、FFN 和 LN。**E 内部没有 m×m 的记录注意力。** Event 聚合没有时间位置编码；进入 Decoder 才按实际序列位置加 sin/cos。公开 tag 已含部分顺序信息；它不是来自策略的概率分布。完整可见行留在 Store，Event 只压缩环境历史。后续动作的 CE/RL 可经 self-attention、Event pooling 及 old/new 依赖回到 Encoder；同一行还从指针 Key 和 Cross-KV 接收梯度。

给定 m 条记录、u 条实际需编码的唯一新行、N 条可见候选、d 宽度，E 的行编码约 O(ud²)，pooling 投影约 O(md²)，单 query 点积 O(md)，FFN O(d²)。U/C 的对应上下文化还要 O(m²d)。异构批 padding 按批内最大 m 付费。**总发布时间并不只取决于 m**：仍有目录/存活枚举、对公开行投影的全量独立核对、`public_frames(frames)` 遍历历史、建 Bank 时枚举已有 chunks、改变后清空本 World 的 domain 表、选择时构造有序完整域。CE 的 `event_dependencies` 在发布处扫描该版本可见索引；编译能够预存这些整数。每次地址选择和 cross attention 仍读取全部合法行。V `episode.callback:116`、`Writer.publish:30`、F `latent_delta_compile.event_dependencies/score`。

## 4　一个具体 Decoder 决策

取 E、d=128、H=4。若模型刚选了 Recipe，下一步要选 REF。之前的向量为这条 Recipe 的 z；若没有 pending，用 controls[2]。把 φ(("budget",16,paid_left,4,page_left)) 加到该决策输入；不是 Snapshot 的可学习 [4,128] 资源矩阵。在同一发布内已知的连续输入可按 T 个位置预填充。每个例子的历史长度独立决定起始位置。

|顺序|实际张量和运算|谁付费|
|---|---|---|
|1|堆叠 [B,T,128]，加入各自位置的 sin/cos；无通用固定词表 lookup|输入由控制向量、动态候选向量或 Runtime Event 给出|
|2|一次 Linear(128,384)，拆 Q/K/V [B,4,T,32]。只投影新位置，已有 K/V 与新块拼接并按批 padding，施加因果和长度约束|标准 attention 算法，加上当前实现的 gather/copy|
|3|SDPA→输出投影→LN₁(x+out)。Cross Q=[B,T,4,32]，用当前公开银行中已有的 K/V；每个位置只见当时可见行|E 只有一个逻辑 cross bank；Snapshot 另有可选指令来源|
|4|Cross SDPA、输出投影、LN₂；128→256→ReLU→128，LN₃。三处均为 Post-LN。读出线性 [128,128] 得 q|冻结 prefill 只交付块末 q；整段 CE 交付所有位置|
|5|可用 Recipe+END/SUBMIT 或全部已发布 Port 组成候选集合；按矩阵块 QKᵀ/√128，再按该 World 完整域 log_softmax|E 没有额外 Field/IR logits；A 有。给定 teacher 取目标列，在线从 exp(logp) 用独立 RNG multinomial|
|6|将所选行的**输入表示**作为下一步输入。REF 在签发时还原版本化地址。最后的 REF、确定性 APPLY、局部资源 Event 都被纳入历史；无未来消费者时冻结执行器可以不冲刷尾部缓冲|选次数、序列位置、物理 forward 次数分别计|

矩阵友好的部分为投影、SDPA、FFN、同 Key 块打分；动态部分是构造域、查版本、组装所选输入与 Native 页及 lane 调度。来源 V `latent_cache_v3.prefill:12`、`FrozenEngine.run:105`、`latent_delta_run.episode` 的 `advance/pick/vector`、F `latent_delta_compile.score`。

## 5　参数、缓冲区和可训练范围

[逐个矩阵账本](parameter-inventory.json)含模块命名、每个矩阵实际形状、dtype、元素数、是否分配 Adam 状态、持久/非持久 buffer；[Tensor 形状](tensor-shapes.json)给出主要激活。下面的数量按独立物理参数。FP32 参数占 4P 字节；FP32 梯度在分配时另占约 4P；普通 Adam 的一二阶矩约 8P_active，加每个有状态参数张量的 step。优化器选择全部参数、参加本次前向、有梯度和发生非零位移是四个量。

|实际模型/权重|注册参数|实测 Forward 访问|反向连接|优化器张量字节|
|---|---:|---:|---:|---:|
|F A，128 WF|1,598,877|1,383,581|1,363,101|10,905,260|
|F E，128 WF|364,672|364,672|364,672|2,917,516|
|F B/C/D/U，128 WF|各 364,672|各 364,672|各 364,672|各 2,917,516|

六臂的前向计数来自捕获直接作为 ATen 算子操作数的不同 Parameter；按整张矩阵计。相同 4 条样本、19 个监督动作，梯度 dtype 均 FP32。A 的非零梯度张量合计含 804,635 个参数；这不是非零标量数，也不是本步真实位移。这次核验没有调用 step。WF 实际将全模型交给 Adam，冻结数按这个定义为零；没有产生 grad 的参数不分配矩。Adam 在已有矩的零梯度张量上仍可能推动参数。缺少相邻完整权重比较时不能从日志反推出逐标量更新数。

**128 维模块账。** A=主 792,576（含 512 资源权重）+ 头 14,237 + 辅助模型 792,064。后者注册完整模型，实际只使用部分路径。E=Encoder 132,480 + Decoder 198,784 + read 16,512 + key 16,512 + controls 384。Encoder 一个 MHA 的 fused weight [384,128]、bias [384]，out [128,128] 及 bias；FFN [256,128]、[128,256] 及 bias；两套 LN 各有 γ、β [128]。Decoder 多一套 cross MHA 和第三套 LN。A 主干另含 send/receive 各 81,920，numeric 41,344，edge、port_input、port_key 各 20,480，ir_numbers 24,576，table 1,920，ir_kind 1,536，kind 256。完整拆分见账本。Snapshot 有持久 freq，bits 是非持久 buffer，还注册 update_basis；具体持久性由 checkpoint 键核对。E 在 decode 中生成 sin/cos，没有参数化的位置词表。历史 B2 有独立字典张量；不能一律与 nn.Parameter 再相加。

|d|头维度（4 头）|FFN|实际 base-v4.1 D1 参数|成本探针 Adam 字节|
|---:|---:|---:|---:|---:|
|128|32|256|792,064|6,336,740|
|192|48|384|1,679,616|13,437,156|
|256|64|512|2,894,848|23,159,012|
|384|96|768|6,308,352|50,467,044|
|512|128|1024|11,032,576|88,260,836|

这些数字来自 I 的五个 CPU CE checkpoint，单个 base 主网。W 的完整宽度 Foundation 拥有另一套头和辅助网，见 `width_foundation_native_inventory`。**当前 Delta 的 features 固定 128 桶，E 的五宽度训练表不存在。** 仅改变 Decoder 宽度会使其与记录输入维度不符。

历史 W0=16,869；未加入 resource 时的 D1-WD=215,653。在 R 的实际 step-256 donor 上增加 512 个资源参数，D1-R1/D1-R4 都注册 1,598,235，WD 216,165，冻结 1,382,070；D4-R1 注册 2,194,587，WD 812,517，冻结同数。独立 Decoder 权重分别 198,784、198,784、795,136。R4 的四轮梯度汇入同一 block；D4 的三个复制 block 有独立矩和梯度。早期 1,599,901 等口径应与其当次辅助状态登记并列，不能代入 F 的 wf `model.parameters()`。F 没有运行 W0/WD，I 五个宽度没有对应全套 W0/WD 试验，以上作用域不会自动套用。来源 R `recursion_donor.restore:12`、`recursion_train.state:28`，I `large_width.measure`，F `latent_foundation_train.init/train`。

## 6　Token、执行与一条实测轨迹

**Cell** 是一次 callable 及其有序父参数的完整签发，训练曝光按被监督的付费 Cell 计。**Page** 是一批尚待提交的请求。**Run** 是 Native 调度/可见性阶段，模型可在该页签发多个 Cell；并非每个选择都开启新 Run。**Episode** 覆盖多个 Run、同一份奖励账本和终图。**Publication** 是 Native 提供给这一 World 的公开帧；一次发布可以描述很多 **Delta Record**。一个 **encode batch** 是硬件执行时汇集的行或就绪 World，既不是 Run 也不是优化器步。一个 step 在训练账本中是一次 optimizer update。例见下面的两 Cell、八个随机决策、十个符号和二十个保留位置。

[Token 逐项账本及原生回执](token-abi.json) 区分产生者、CE、logp、成本、KV 和验证。入口保留 Recipe 的目录编号；REF 指向公开行而非固定全局词表项。在 Snapshot 整数 ABI，BOS=-1、END=0、APPLY=1、Recipe=2+i，REF 从当前 offset 起；SUBMIT、HOLE 取决于当前 PageView。Delta 的控制向量内部索引 0/1/2 对应 END/SUBMIT/APPLY-BOS，不能当作上述整数 ABI 编码。Higher 是一种可选 callable，不需要每个 Higher 独立的神经参数。确定性签发、验证、注册没有策略 logp。达到外部预算的收尾不能当作采样 END。P `abi.decode_word:13`、P `episode.episode`、V `episode.callback`。

**真实多 Run 见证。** M 的 b1024-v1/positive.jsonl.gz 第 10 条，seed 1000138，第一批更新前的 E-32777。此次用同权重、独立 Native receiver 和原始 seed 从正常初态重新采样，逐项核对所选动作、签发请求、counts、credit、unused、layout 和终图。表中是保留路径的真实 Decoder 序列；“读出”指该位置预测下一动作。发布后第一个决策仍须输入当前资源。冻结优化可省掉终末无消费者的物理 prefill。

|位置|输入或因果边界|读出/执行|
|---:|---|---|
|0|Run 1 发布 Event|初始目录和公开行可见|
|1|起始控制向量 + 预算|选 Recipe 2|
|2|Recipe 2 + 预算|选 REF (−3,0,v0)|
|3|上一 REF + 预算|选 REF (−1,0,v0)|
|4|末 REF|消费已选参数|
|5|强制 APPLY|签发 token 1，run 1，rule 2|
|6|付费额度变化 Event|原生结果尚未成为父引用|
|7|起始控制向量 + 新预算|选 SUBMIT|
|8|SUBMIT|交回当前页|
|9|Run 2 发布 Event|出现 token 1 的可见产物|
|10|起始控制向量 + 预算|选 Recipe 8|
|11|Recipe 8 + 预算|选 REF (1,2,v1)|
|12|已选 REF|消费自产对象|
|13|强制 APPLY|签发 token 2，run 2，rule 8|
|14|付费额度变化 Event|更新页内资源|
|15|起始控制向量 + 新预算|选 SUBMIT|
|16|SUBMIT|交回当前页|
|17|下一 Run 的发布 Event|新公开状态|
|18|起始控制向量 + 预算|选 END|
|19|END|终止；无后续采样|

回执为 2 个有效操作、2 个付费请求、10 符号、**1,980 ticks**。这次计算发生了真实跨 Run 消费，没有使用 BAKE。账本保存每个 Event 的完整 record、每个决策域大小及 logp。事件数包括按请求产生的资源 Event，不能只按 Native 发布次数估算 Decoder 长度。

**Recipe 的几个独立协议。** 精确 Recipe 的 `entry` 把 native rule/group/wire layout 编译成有序 IR。EXTERNAL 引用外部参数、LOCAL 引用前序结果；原查询的重复变量、LET/COPY、输出地址和 Effect 由原生计划验证。参数化表示可重复使用结构，紧凑精确表示仍需确定具体的合法 Recipe。Y 的符号 Fuzzy 在神经目录中保留待具体化字段，依据已经选出的 REF/字段解析具体实例，再执行 Native 验证；错误具体化可能是付费拒绝。H 的连续 HOLE 有真实跨步张量依赖，D/E 梯度断开比较属于那一研究的命名，不等于本报告 F-D/F-E 的 Event 对照。Snapshot 的部分句柄是已绑定槽位和原 callable 的重选，亦不同于 Fuzzy 知识参数。General Trace 的 `causal/verified` 从真实调用依赖取得 scope，`Catalogue.append` 要求匹配 program_id 和 native witness；布局可嵌套参与后续组合，等价布局和首次激活受原生协议约束。V `graph_native.py`、`ripsat_small_v4/vocabulary.py:32,97`、`lesson_fusion.rollout:48`；Y `fuzzy_train.train:74`；H `fuzzy_edges.main:7`。

**注册的失效边界。** 单条 Snapshot Recipe 编码理论上独立；重建目录视图时仍可能重新 batch encode，辅助网还会用自己的权重重编码。新目录会改变入口归一化、common bank 和之后的决策。E 的已有局部 z 不随加入别的行变化；新行 Key、cross 投影和版本按需更新，已有注意力输出只保留当时语义。Encoder 输出、pointer Key、cross K/V 是三个不同张量。跨 World 编码次数由文本身份、引擎代次、批次与 LRU 容量决定，不能把共享 Recipe 个数当作永远只执行一次。E 的 primitive Foundation actor 可以接收预置 layouts、按已发布调度项选择；它没有在本循环自主构造新 Higher 的动作。

## 7　缓存与 1024 World 调度

```mermaid
flowchart LR
  t[prior self KV chunks] --> a[append only new K and V]
  a --> b[dense gather / pad historical chunks]
  b --> att[causal SDPA]
  del[versioned row edits] --> w[private Writer dirty pages]
  w --> bank[immutable cross Bank]
  bank --> att2[cross SDPA or per-page exact reduction]
  old[old Bank] --> past[historical positions keep original semantics]
  opt[optimizer changes parameters] --> gen[new engine / recompute learned rows]
```

[缓存账本](cache-inventory.json)逐项列出 key、value、作用域、失效及物理复制。Native 已验程序可跨 World 共享 Rust Arc，World 仍有私有 graph、触发、注册目录和账本；跨 Run 的私有句柄也不会因为同一文本而合并。对象地址/版本保留在 public record 内。B/C/U/E 保留局部字段和引用，跨行关系主要交给 Decoder 对完整可见集合及历史做 cross/self attention；局部 Key 不再带 Snapshot 的全局消息传播。Union 成本取决于真实发生改变、退役和重发的行；一次语义上很广的 union 仍可能使很多新行需要编码。

**共享做到哪里。** `records` 使用当前引擎中的完整 canonical 文本，批内先 `dict.fromkeys` 去重，未命中一次批量调用，输出 z、cross、key 的行视图。相同初始 Memory 的共享发生在行和块级；程序验签、World 构造、事件池化、域枚举依旧发生。单调度器串行提交一个神经 stage，没有通用的多引擎异步 in-flight 请求表。`bank` 以有序页面文本为身份，`scores` 以有序候选块为身份；多个相同块一次 QK 矩阵乘，之后按每 World 原顺序恢复 logits 并完整归一化。发生小修改时相同块可共享；不具有固定全目录不可变基座加任意稀疏 overlay 的统一打分内核。贴近满页的插入、删除和重排可改变后续块的身份。

**Self-KV 的真实代价。** V3 共享前缀键包含 parent id、cross chunks、形状、dtype 和神经输入的实际连续字节。前缀请求可批内去重，跨批最多保存 128 个、历史长度 ≤64 的条目。语义相同但物理 cross chunk 不同会漏命中；比较输入还要付复制/哈希成本。页引用确实持久，历史 Q/K/V 投影不用重跑；dense attention 仍 `cat`、`pad_sequence` 全部历史 K/V。Cross 输入尺寸不太悬殊时也重新拼接/填充；超过不均衡阈值时逐 bank 计算后按全局 log-sum-exp 精确归一。Views 可以持有整个 fused QKV 批次的 backing storage。原 V3 高共享 5.56× 是 drain 后缓存物理/实际引用字节比。新 1024 高共享账本约 **2.82–2.90×**（最后版本该块三次），历史 5.56× 不能当作当前恒定倍率，物理放大仍然存在。V `latent_cache_v3.prefill:12, FrozenEngine.run:105, storage_metrics`。

**END 分叉。** `latent_delta_accept.branch:98` 及同文件的 Pages fork 检查验证相同前缀、后续独立计算；V2 的 `Pages.append` 在部分填充页上会复制尾页。冻结历史 KV 可以引用共享；真实 Native 状态、采样流、剩余预算、目录、当前 bank 和输入均必须匹配。该见证没有验证任意两个相似 episode 的完整状态零复制。模型更新后，旧行为 logp 可保留为数据；依赖已更新参数的张量不得作为新策略图。V 的 `validate_generation` 检查参数对象及版本，旧 engine 遇变化报错，不自动修复陈旧缓存。

```mermaid
flowchart TD
  input[ordered distinct World requests] --> fiber[greenlet per live World]
  fiber --> rust[Unix socket / private Rust thread / graph]
  rust --> fd[selector marks publication readable]
  fd --> ready[runnable worlds]
  ready --> queues[ready buckets by stage and shape]
  queues --> rows[records / bank]
  queues --> events[unified_query or original events]
  queues --> decoder[prefill includes one-token decode]
  queues --> score[scores then per-world full log softmax]
  rows --> ready
  events --> ready
  decoder --> ready
  score --> rng[private RNG / signed cell or END]
  rng --> fiber
```

**没有一个线程同时跑 1024 条 Decoder。** cohort 上限可到 1024，Torch 单 CPU 线程配置，单神经调度器优先取最长就绪桶，最多取 32 个请求；每个 World 的原生 Unix socket 对面有一个可 join 的 Rust 线程。之前的基线每活跃 receiver 另起可执行文件。现在库在同一进程中运行，读取未就绪时 greenlet 让出，selector 有可执行工作时非阻塞轮询，全部等待时阻塞等 FD。各 World 完成 publication 后独立恢复，没有全局 Run 栅栏。单次同步神经调用、阻塞写入/收尾、Python 数据搬移与主机资源竞争仍可延迟其他 World。Event 与一般已知 token 共用 prefill stage，单 token decode 也属于 prefill；没有五条独立的物理执行流水线。V `cohort_native/server.rs:8,35,48`、`receiver.ReadyLines/open_world`、`cooperative_map:248`。

**还原 2.947723 秒这一条原账本。** 它是 `48879f3` 存档的低共享中位试次，1024 World、528 个初态、2,871 付费、144 有效、109,208 ticks。一次 stage dispatch 可包含多条 World 请求，或触发多个 GEMM。

|stage|调度批数|World 请求数|能从源码确定的含义|
|---|---:|---:|---|
|records|39|1,141|20,771 个请求行，4,789 个真正编码，15,660 个历史命中；其余为批内合并。不是 39 次必定非空的 Encoder forward|
|bank|39|1,141|22,771 逻辑行，堆叠复制 12,762 行|
|unified_query|138|4,012|138 次合批 Event pooling；每批不同发布长度|
|prefill|605|17,683|该试次 prefix_reused=0，因此 605 次实际 prefill；追加 25,865 个位置，读取历史 282,674 个位置|
|scores|595|17,566|243,582 候选行次，24,028 行次可和别的 query 共享打分；每个不同候选块一个 GEMM，原账本未记精确 GEMM 数|

历史 gather 的计数公式给出 **289,458,176 字节**；这是按长度和 dtype 核算的历史数据量，未包含所有 padding、控制流和分配器复制。历史 KV 无重新投影不等于零拷贝。每个 stage 从 1 到 32 的实际宽度直方图、cache stats、物理/有效字节均保存在 [成本账本](runtime-costs.json)。该 2.95 s 包含每 World proof 格式化，不含装权重及最终整份 ledger 写盘。新 wire 试次另列 online_wall。两次测量不能混成一条轨迹。

## 8　完整 CE 与数据

```mermaid
flowchart LR
  native[validated execution and final graph] --> compile[compile_page: ops blocks domains labels keep]
  compile --> A[Snapshot reconstruct Run views / packed teacher]
  compile --> B[Delta records projected once per plan]
  B --> E[event_dependencies / event batch]
  B --> bank[per-position published bank and candidate domain]
  E --> dec[one causal decode per trace across Runs]
  bank --> dec
  dec --> selected[gather supervised full-domain target logp]
  A --> selected
  selected --> loss[sum kept NLL / total supervised decisions]
  loss --> grad[backward / clip 1 / Adam / checkpoint]
```

**编译与泄漏边界。** F 实际读取 14,632 条 base 中共同支持的 14,560 条，72 条结构 Fuzzy 被显式排除；另有 1,064 张编译页面的 4,712 个合法切点，5 个 HOLE/handle 切点另列。每 256 个来源行一个共享 shard。A 使用既有 Native guides 和 Snapshot supplement；B–E 读取 `records,blocks,events,ops,positions,domains,labels,keep`。编译核对 token/run/rule、真实父对象版本、arity、完整域内索引、请求消费及终图。每次曝光不需要重新做 Native 搜索；神经输入与 encoder 输出必须用当前权重重算。共享切点不是独立新图。F `latent_foundation_data.prepare:28`、`latent_foundation_snapshot.prepare_snapshot`、`latent_delta_compile.compile_page:8`。

**训练。** 16 个样本行构成一个逻辑更新。整个保留轨迹共 20,432 次样本行曝光，1,277 更新，32,777 完整 Cell、162,778 个动作目标。实际每步 Cell 和目标数变化。Delta 的物理策略为 Python 逐样本调用 `score`，在样本内部合批所有版本行、Event 和整段因果 token；这与 16 条 trace 一次 dense Decoder forward 有实质差异。A 根据 Run 分段，批量 teacher forcing；视图依赖、动态读出和辅助特征有独立的 Python 路由。F 的 A 开启 independent CompiledPrograms，不能把 D 分支另一个 `--static-operands` 实验的吞吐算到这条学习曲线。F `Dataset.objective:37`，D `recursion_ce.loss`、`dense_context.CompiledPrograms`。

每条 Delta plan 中控制行占 0..2，后接各版本的记录；先投影完整 rows，再按公开 `blocks[i]` 为每个 token 取当时的 cross bank，按当时的 `domains[d]` 取候选 Key。即使未来记录已编码，也不出现在较早 token 的 attention 或 softmax 域中。C/D 对已知 Event 一起编码；U/E 的前后记录索引指向同一可微 rows，保留负旧、正新和指针路径，多个消费者的梯度由 Autograd 求和。F `latent_delta_compile.event_dependencies:69, score:99`。

令 K 是这一批所有保留的随机动作，CE=−Σₖ logπ(aₖ|sₖ)/|K|。真实 END/SUBMIT 可监督，确定性 APPLY 和 Event 不作为动作目标，仍可占因果位置、对后续 Loss 有影响。多个合法示范可分别进入数据，Foundation 这个目标取该示范选中的动作，不自动合并所有合法答案。I 的 width 诊断另有 set-CE，计算 logsumexp(全域)−logsumexp(可接受目标)，按每个样本的位置均值再平均。两种 CE 数值不可直接比较。训练 CE 是当前更新的真实批均值；F 的验证 CE 为全部验收决策的 NLL 总和/目标总数，首 REF 和联合 REF 是另报的 teacher 条件指标。A 的 teacher 仍允许 HOLE，primitive 自主评估与 B–E 的部分句柄预算为零，因此“目标相同”也不意味着完整分母相同。

WF 学习模式下 Adam LR=3e−4、clip=1、seed 113 初始化、718209 排序，`zero_grad→objective→backward→clip→step`。里程碑才做完整评估。WD 则由 R donor 的命名参数、Decoder 及资源组决定，冻结 Encoder 仍前向贡献上下文；不会得到该组的 Adam 更新。两条学习路径分别报告。Snapshot A 的独立验收为 9/72 正目标完整完成，E 为 4/72；A 的 17,027 与 E 的 6,878 是整个验收面板净 ticks。较小的 Delta 更快，并未在这次单种子匹配学习中超过 Snapshot 的自主完成率。

## 9　真实 RL、复用及奖励

```mermaid
flowchart LR
  s[initial states x eight siblings] --> roll[no_grad frozen engine private RNG]
  roll --> rc[native receipts / signed actions / old logp]
  rc --> adv[within-state leave-one-out advantage]
  rc --> plan[build verified plan with original versions]
  plan --> enc[recompute differentiable records / events]
  enc --> lp[current decoder and full-domain logp per trace]
  lp --> check[behavior logp validation]
  check --> loss[trajectory sums weighted by advantage]
  adv --> loss
  loss --> opt[accumulate then clip and take one Adam step]
```

**早期 C。** V2 同状态 8 兄弟，最多 4 个采样 worker，`no_grad`，历史 C checkpoint 上新 Adam LR=3e−5。每条轨迹用选择序列再过 Native，检查终图、奖励、每个 logp，然后逐 trace 可微 replay。8 次更新中存在成本差产生的梯度，没有观察到新增有效贡献。不能以这条历史结论描述今天的 E。V `latent_delta_v2_rl.main`。

**当前 E 大批实训。** M 从 F 的 E-32777 恢复模型和 Adam，LR 改为 3e−6，clip=1。Global batch 可取 8、32、128、256、1024，对应 1、4、16、32、128 个八兄弟组。在 496 个训练初态独立于 32 个留出状态上取样，World 有独立种子和原生图。保存行为 logp、帧、动作 Run、签发与回执，行为版本在采样和这一步反向之间固定。令 Gᵢ 为原生 ticks，Aᵢ=Gᵢ−(ΣⱼGⱼ−Gᵢ)/7；无优势标准化、无 Critic、无 clip-ratio。Loss=−ΣᵢAᵢΣₜlogπθ(aᵢₜ|sᵢₜ)/B_global。每 8 条重算一次 scores、调用 backward，用全局 B 作分母，累完才裁剪和 step。这是普通同策略 RLOO。同状态全同收益时该组当前策略梯度为零。

**有真实 1024 轨迹更新。** 第一次 128 组有 116 组收益有差异、32 组有生产性贡献，2,877 付费请求、112 个有效操作、77,092 ticks；采样 3.309 s，完整更新 5.660 s，backward 1.023 s，行为回放最大误差约 5.01×10⁻⁶。这组累计 4 更新、4,096 条训练轨迹、556 个有效操作。组内样本共享可微行图，聚合 Event 后仍 `for plan: net.decode(...)`，按各自域分组打分。**采样并发 1024、逻辑优化批 1024、反向微批 8、Decoder 实际逐 trace** 同时成立。V 中只有 choices 的简化 rollout 接口不足以直接替代 M 的 page-recording adapter。M `massive_train.collect:43, train:69`、`massive_replay.plan_for:7, scores:39`；逐批来源见成本账本。

**历史 General Trace 与经验复用。** O `discovery/reuse_train.batches:22` 一批两组八兄弟。以 ticks/1000 为回报，普通/Clipped RLOO 用组内 LOO；GRPO-style 用组内中心化再除总体标准差（下限 1e−8）；PPO-MC actor 用另一组的均值作常数 baseline，没有学习的 Value 网络。另一份 64 条冻结诊断的交叉组 baseline 使用其余七组，不能代入 16 条实训。O `overnight_margin.py:61–80` 在 fresh RLOO 用 −AΣlogπ/16；复用时 rₜ=exp(logπ_new−logπ_old)，unclipped 用 −ΣArₜ/16，clipped 用 −Σmin(Arₜ,A·clip(rₜ,.8,1.2))/16。优势从冻结回执确定，第二遍开始是旧行为数据上的逐动作 surrogate，并非轨迹级精确 IS 或纯 on-policy。需要分别核算每次采样、每次 replay 与每步 Gate。E 的 1024 普通 RLOO 没有自动开启这套复用。

**额外探索协议。** END Retry 从已尝试停止的历史分叉再探索，成功后若要监督原 END 前的状态必须另作合法重放；失败重试不构成饱和证明。Parallel Lane 可共享 Native 图发布，也可为独立图，不能当成同状态 LOO 兄弟。General Trace 从真实 producer→consumer 依赖建立 scope，在 BAKE/continue 选择上保留 logp；确定性编译注册不加策略项。未来复用收益可经同 episode 的整轨迹优势影响此前 HOLE、绑定、BAKE；没有跨独立 episode 的普通 RLOO 梯度。Higher 目录的 owner、native witness、版本、触发、重复贡献去重必须随轨迹一致。V `trace_boundary.py`、`graph_native.py`、`lesson_fusion.rollout:48`，V1 `latent_delta_accept.branch:98`。

**奖励公式。** P `cem_v11/abi.py:42`：从 receipt.credit.origins 按已签发且有 parents 的 token 累加 effective；native 是所有 origin 的合计，两者不保证相等。paid=len(tape)，ticks=1000·effective−5·paid−symbols。拒绝和无新增的重复请求仍花付费及符号；正确 END/SUBMIT 有符号成本；HOLE 在启用路径产生选择成本，没有专门的思考奖励。General Trace 另用带 Higher origin 的去重计账，`lesson_fusion.py:139` 将实际 segments 及抽象选择计入 symbols，以 1000·ops−5·paid−symbols 结算。注册本身不送贡献。Event、hash、Encoder、空闲等待、训练墙钟、循环轮数不直接进入该 reward。模型观察真实公布的付费总量/剩余和页额度，以及公开 Run/规则、行和版本；不能据此读出未来合法绑定数或收益。相同 ticks 的模型可以使用显著不同的神经计算。

## 10　与同宽自回归 Transformer 的对应关系

```mermaid
flowchart LR
  ids[fixed token IDs] --> lm[embedding / causal decoder / fixed LM head]
  lm --> tool[serialize call] --> env[external environment]
  env --> response[tool result tokens] --> lm
  env --> delta[verified versioned Native Delta]
  delta --> store[CEM dynamic row store and pointer domain]
  store --> cross[versioned cross KV and Event positions]
  cross --> decoder[causal self attention / FFN]
  decoder --> ptr[per-world full-domain softmax] --> env
```

|环节|普通 decoder-only LM|接同一 Native 工具的 LM|CEM 的实现差异|
|---|---|---|---|
|输入和输出|固定 embedding 和固定词表投影|把工具参数和结果变为词或结构位置|输入取动态 z/Port，按目录或 REF 域打分；仅保存 token ID 不能恢复输入|
|历史|因果 self-attention、位置和 KV|响应要进入历史|E 跨 Run 追加 Event，另有版本化 cross bank；A 按 Run 重建视图|
|上下文|通常只有 self-KV|可把环境文本置入前缀|E 还对可见行 cross attention；A 另有按所选规则开放的指令 bank|
|训练|固定序列可 teacher force|轨迹也可离线验证|E 已按 trace 整段 CE；动作域和 cross-context 都按位置变化|
|采样|串行产生下一词，可 continuous batch|工具未返回需暂停相关序列|Native 请求、版本和隔离必需；每 World 一个 OS 线程、JSON、dense repack 属于当前实现选择|
|前缀与回放|相同权重和输入可共享|须考虑工具状态|CEM 还要匹配 cross 内容；可微 Replay 重建域、版本、Event 依赖及行为概率|

**标准 Transformer 固有成本**包括矩阵投影、长历史 attention/KV、动作间因果依赖和学习更新后的权重失效。**动态环境必要成本**包括独立 Native 执行、发布边界、身份验证、合法动作生成及完整域归一化。**现实现可减少的成本**包括历史 cat/pad、重复序列化与全帧核对、逐样本 CE/Replay decode、小就绪批及跨上下文反复组装。工具型 Transformer 也会遇到环境等待；直接拿普通文本 tokens/s 衡量 CEM 会把三类成本混在一起。

## 11　实测性能与计时边界

以下为同一数据流的 32,777 Cell、162,778 个监督动作、单 seed、CPU、逻辑批 16。Cell/s 与动作/s 的分母是学习计时，含前向、反向、裁剪、步进及数值检查；最右侧运行墙钟另算。GFLOPs 从实测批的支持算子外推，漏计 Native、Adam 和未支持算子。A 有恢复和较高主机竞争，跨架构差不能全归因于网络。数据预编译及独立评估不在每步 compute 计时中。F `latent_foundation_train.train`、原始 `curve.jsonl`，详见[成本账本](runtime-costs.json)。

|分支|Cell/s|监督动作/s|前向累计 s|反向累计 s|优化阶段 s|学习 s / 运行 s|终验有效操作 / 净 ticks|
|---|---:|---:|---:|---:|---:|---:|---:|
|A|30.08|149|691.62|390.30|7.90|1089.82 / 1154.28|18 / 17027|
|B|710.66|3529|25.82|18.20|2.09|46.12 / 50.17|6 / 4753|
|C|292.98|1455|77.19|32.61|2.07|111.87 / 115.61|6 / 4919|
|D|282.60|1403|78.49|35.44|2.05|115.98 / 119.71|4 / 2762|
|U|394.00|1957|46.16|35.00|2.03|83.19 / 86.15|8 / 6860|
|E|434.01|2155|43.48|29.93|2.11|75.52 / 79.24|8 / 6878|

监督动作/s 与 Decoder 位置/s 不同；完整训练没有逐步位置总计。峰值 RSS A 2.64 GB、E 1.29 GB（十进制，进程级）。Dense CE 的另一个 WD-128 匹配测试在 32,770 Cell 上记录 44.02→152.25 Cell/s；该 WD 快路径的加速倍率不能乘到 E 的训练结果上。

**冻结推理。** 2.947723 s 的低共享试次得到 347.39 trace/s、973.97 paid Cell/s、6,933.15 符号/s、48.85 有效操作/s、37,048.26 ticks/s。追加 25,865 个 KV 位置，约 8,775 位置/s。V 最新 wire 的同一模型在 1024 高/低共享分别达到 1098.45/368.33 World/s（六次在线计时中位数，包含各测量块的首轮，模型已加载）。历史 native program 共享实验中峰值进程 footprint 从约 4.76 GB 降到 1.17 GB；drain 后缓存放大率是另一个指标。缺少同权重、同原生任务、同预算的 1024-World Snapshot 对 E 推理速度对照。

**真实 RL。** M 的 1024 臂有 4,096 轨迹、11,775 paid、556 effective，学习 25.735 s，其中采样 16.427 s，回放及步进合计 9.307 s（已经包含 backward 3.867 s）。学习期约 457.6 paid/s，采样期约 249.3 trace/s。相同曝光的 256 臂有 16 次更新，学习 19.456 s。**1024 臂留出新程序为 54 次有效操作，未超过 Foundation donor。** 更高冻结吞吐不保证更高单位墙钟学习收益。

**未知。** 原 ledger 没有逐项统计每条 Native socket 的独占核秒、每个候选矩阵的硬件复制字节和缓存查找总墙钟。逻辑行数不能直接当作内存总线统计。成本 JSON 另附 I 的完整进程 CPU user/system 秒和微计时，只适用于对应 run。Torch 一个 CPU 线程并不限制所有 Native 线程只用一个核。没有同任务同精度的成熟 GPU LLM 基准可算训练效率比。

## 12　Scaling 风险与决策

固定 4 头、FFN=2d、D1 的 base-v4.1 矩阵合计 P(d)=40d²+1068d，精确复现五个实际 checkpoint。Delta E 的现有神经矩阵形式为 22d²+33d，但其输入 φ 固定 128 维，后一个式子只是宽度推广时的矩阵计数。增加一个独立的 128 维 Decoder block 增 198,784 参数；再执行一遍共享层不增加这份参数。扩宽时 Q/K/V/O、FFN、方形 pointer/read 矩阵约按 d² 增长；IR 与数值特征的固定输入投影、embedding、LN 和资源参数只按 d 增长。固定 d 时改变头数改变分块与每头宽度，标准投影参数量不变。

|参数目标|二次项主导时宽度约增至|WF 权重、梯度、矩总额约增至|固定深度及轨迹下 KV/行宽约增至|
|---:|---:|---:|---:|
|2×|1.41×|2×|1.41×|
|4×|2×|4×|2×|
|8×|2.83×|8×|2.83×|
|16×|4×|16×|4×|

实际目标应解 P(d) 并选能分头的维度。FP32 WF 常用预算约 16 字节/活跃参数（权重、梯度、一二阶矩），另有 step、临时激活和分配器。普通冻结参数一般只付权重内存。self attention 算术项 O(S²d)，线性层 O(Sd²)，cross attention O(SNd)，动态域打分 O(决策数·候选数·d)。Snapshot global attention 有 O(N²d)，E 的单 query 发布没有这一项。固定参数量不能预测一次训练耗时，尤其不同采样策略还会改变 S、N 和 Native 付费次数。

|活跃 World|每 World 保留 256 位置时仅 self KV 的理论容量|实测边界|
|---:|---:|---|
|64|16 MiB|有冻结 ledger|
|256|64 MiB|有冻结 ledger|
|1024|256 MiB|有冻结及独立 RLOO 账本|
|4096|1 GiB|本审计的同一多 Run E 工作量未测|
|16384|4 GiB|同上，线程及内存吞吐不可线性外推|

假设 D1、d=128、FP32、等长且独立，公式 W·S·2·d·4 字节；不含 backing 放大、cross-KV、指针 Key、Native graph 和线程栈。增深时每个物理/循环计算层都需要匹配的历史状态。真实 prefix sharing 使物理字节下降；fused batch views、padding 可能使其上升。GPU 若每动作同步 CPU Native 即会损失批量效率；CPU 结果不能定量预测 GPU 收益。

### 架构决策结论

1. **当前 CEM 有两条实际神经主线。** Snapshot 是结构化 Recipe 编码、Memory GNN/全局 attention、动态指针和条件残差；Delta E 是局部行编码、共享单 query Event、跨 Run self-KV 及版本化 cross/pointer bank。两者连接同类 Native 环境。
2. **交付状态。** 动态版本化寻址、跨 Run 消费、符号抽象的原生验证、真实闭环 RL、1024 World 冻结执行和 E 的千轨迹逻辑优化批都有证据。条件拟合、Native 可编译递归深度或一次自主复用都不足以证明普遍自主递归学习。32K 单种子比较没有证明 Event 具备长期能力优势。
3. **热点按入口变化。** A 和 E 的长程 CE 最大累计阶段都是 forward；E 仍逐 plan decode。E-1024 的 RL 主耗时为采样。推理已定位到历史 gather、低共享大域读取和 CPU 数据组织；没有覆盖所有场景的独占时间排序。最难组织为大矩阵的是不规则发布、原生控制流和变长域，而非 FFN。
4. **只选三项时**，第一，把不同 trace 的 CE/RL Decoder 合成真正的异构序列批，保留每位置 bank/domain 和原 Loss；直接针对真实学习循环。第二，让 self/cross 页能被 attention 直接消费，减少历史 cat/pad 和 backing 保留；可用同一低共享轨迹的 289 MB 历史 gather 及墙钟检验。第三，把版本化候选与 publication 元数据、Native 交接变成可批处理的接口，保留 World 内顺序、合法触发和完整域，测量省下的全表组装、序列化与线程等待。本次没有实施这些改变。
5. **距标准 LLM 效率没有可信的单一倍数。** SDPA、稠密投影、因果 teacher forcing、优化器及部分缓存原语可直接复用；动态 cross bank、世界专属指针归一化、Event、Native 调度、receipt-aware replay 需要自定义适配。应让工具型 Transformer 使用相同 Native、公开信息及预算，再同时比较神经耗时、等待、任务完成率和净收益。现有结果能说明时间花在哪里，不能预测切换成熟框架后的倍数。


## 训练曲线与指标口径

Foundation 六臂各 32,777 Cell、1,277 次更新。训练 CE 展示最近 32 次更新的均值，开发 CE、有效操作和净收益使用实际评估点；图中连线只帮助阅读。该规模低于项目用于正式架构能力比较的每模型 500,000 次完整目标曝光要求。[DL 曲线](/Volumes/EggFuseWorkspace/experiments/cem-architecture-audit/foundation-learning-curves.png) · [逐更新及评估账本](/Volumes/EggFuseWorkspace/experiments/cem-architecture-audit/foundation-learning-ledger.csv) · [MLflow E](http://127.0.0.1:6100/#/experiments/16/runs/89fd94368d9b4545935453350e2819d8)

RL 历史归档按采样轨迹、学习墙钟及估算神经计算量展示独立评估净收益。B1024 每 1,024 条采样轨迹更新一次，四次更新共 4,096 条。逐更新账本另有真实训练收益、贡献和梯度范数，未记录逐更新策略 loss 标量。[RL 曲线](/Volumes/EggFuseWorkspace/experiments/massive-rloo-v1/learning-curves.png) · [评估账本](/Volumes/EggFuseWorkspace/experiments/massive-rloo-v1/curves.csv) · [训练账本](/Volumes/EggFuseWorkspace/experiments/massive-rloo-v1/b1024-v1/updates.jsonl) · [MLflow B1024](http://127.0.0.1:6100/#/experiments/0/runs/ad9bb74ccdac417086812f292b7ee24a)

## 附录　实际加载的源码

同一个运行入口会从多个工作树导入实现。以下路径由运行时函数对象定位；逐文件 SHA-256、Git 版本及符号行区间见 [源码清单](architecture-variants.json)。

|调用点|实际加载位置|工作树提交|
|---|---|---|
|fresh|[foundation_scratch.py L11](</Volumes/EggFuseWorkspace/experiments/foundation-capacity-interface/recovered-src/autonomous_bake/foundation_scratch.py:11>)|`38b01a9`|
|snapshot|[v41.py L49](</Volumes/EggFuseWorkspace/dense-ce-runtime-v1/src/ripsat_small_v4/v41.py:49>)|`e231be8`|
|catalogue|[recipe_graph.py L62](</Volumes/EggFuseWorkspace/experiments/foundation-capacity-interface/recovered-src/full_lesson/recipe_graph.py:62>)|`38b01a9`|
|decode|[model.py L62](</Volumes/EggFuseWorkspace/dense-ce-runtime-v1/src/ripsat_small_v4/model.py:62>)|`e231be8`|
|field|[scr.py L42](</Volumes/EggFuseWorkspace/experiments/foundation-capacity-interface/recovered-src/full_lesson/scr.py:42>)|`38b01a9`|
|ir_score|[s2_ir_route.py L161](</Volumes/EggFuseWorkspace/experiments/foundation-capacity-interface/recovered-src/full_lesson/s2_ir_route.py:161>)|`38b01a9`|
|ir_future|[s2_ir_route.py L167](</Volumes/EggFuseWorkspace/experiments/foundation-capacity-interface/recovered-src/full_lesson/s2_ir_route.py:167>)|`38b01a9`|
|readout|[scr.py L24](</Volumes/EggFuseWorkspace/experiments/foundation-capacity-interface/recovered-src/full_lesson/scr.py:24>)|`38b01a9`|
|ce_snapshot|[recursion_ce.py L30](</Volumes/EggFuseWorkspace/dense-ce-runtime-v1/src/cem_v11/recursion_ce.py:30>)|`e231be8`|
|ce_delta|[latent_delta_compile.py L99](</Volumes/EggFuseWorkspace/latent-delta-foundation-v1/src/autonomous_bake/latent_delta_compile.py:99>)|`c379c48`|
