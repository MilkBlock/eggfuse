# EggFuse ABI Doc · 真实样本回放

从[数据集质量表](http://127.0.0.1:8735/reference?page=dataset-quality&review=off)点最后一列，在当前数据集行下面抽取一条真实记录。可同时展开多个数据集，各自筛选、播放和切换分叉。收起时释放本行的布局线程。要直接比较同一前缀的两个后继，打开 [DS1-grid 第三槽](http://127.0.0.1:8735/reference?page=dataset-quality&review=off&dataset=DS1-grid&id=DS1-grid.bd3bbe0d229603ce.31&step=8&target=1)，在「Binding 分叉」里切换地址，核对 P1 和 P2 是否保持不变。

## 用两条都正确的记录看联合 Binding

[打开同终图 R90](http://127.0.0.1:8735/reference?page=dataset-quality&review=off&dataset=Fresh-Same90&id=Fresh-Same90.bc1334d068380fab.2&step=2&target=1)。切换 P1 会打开另一条签发记录，P2 随之变化。对照条按源文件中的表序与共享字段别名核对目标投影。终图是否相同由四格核验的独立 Native 回执回答。交叉控制不加入抽样，也不替换当前回放。

主仓 b5b56b2b 的 `Fresh-Same90.jsonl.gz` 含 R90、R91 各两条。可选的 `Fresh-Same90.native.json` 摘要前缀 292fa735，末步四格核验分别覆盖 4/364² 和 4/357²。原配终图前者相同、后者不同。两组正例都经签发，不能将交叉拒绝当作模型得分。

同一批 39 份回执有三种保留顺序，均为 646 条签发、269 种完整具名调用、165 个有序祖先。分片名加 `.jsonl.gz`，分叉按各自保留的原始位置重算。三个范围都不继承其他分片。各行的抽样入口均在质量页内嵌展开。

| 回放分片 | 位置声明 | 输入顺序 | 可换第三槽 | 同投影仍有分叉 |
|---|---|---|---:|---:|
| Fresh-Append | [all39.json](replay/all39.json) | 新批最后 | 13 / 52 | 0 / 50 |
| Fresh-PairFirst | [rep39.json](replay/rep39.json) | 新批最前 | 13 / 52 | 2 / 54 |
| Fresh-PairPlus | [both39.json](replay/both39.json) | 新批最前，Fresh-Third1B 第二 | 17 / 52 | 2 / 58 |

静态核算使用 [projected_forks.py](offline/projected_forks.py)。从本目录运行 `python3 -IB offline/projected_forks.py /ABS/verified /ABS/eggfuse/python/eggfuse/metrics/ds_projected_forks.py`，只向标准输出写 JSON。第二个参数须为主仓 b5b56b2b 已核对摘要的独立统计模块。只读现有分片，按发布、继承与私有范围分别输出，签名不符即停止。完整回放数据上的 33 个范围核验见 Metrics 手册 ds_projected_forks_v1。没有训练曝光和验证集结果。

## 用已有离线导出启动

项目入口复用 AideDoc 的 Portal、目录、评论和 Graphviz 资源，在 `127.0.0.1:8735` 同时提供 ABI 工作台和行内回放。已有服务运行时直接打开上方链接。原版 `aidedoc` 命令只启动通用工作台，使用行内回放时请从下方入口启动。两者不要同时占用 8735。

在仓库根目录执行以下命令。将 `path/to/verified` 换成仓库外存放四个 `<数据集编号>.jsonl.gz` 文件的目录。第一条校验完整导出、文档中的抽样数量和固定分叉链接，第二条用已有的 AideDoc 0.4.0 Python 环境在前台启动整个站点。稀疏检出需包含 `docs/abi-contracts` 和 `docs/abi-explorer`。

```sh
python3 -B docs/abi-explorer/check.py path/to/verified
"$HOME/.local/share/uv/tools/aidedoc/bin/python" -IBu docs/abi-explorer/server.py path/to/verified
```

- 校验和回放只读本机压缩文件，无需训练环境、SSH 或数据库。样本、数据库和导出目录均留在版本库外。不要公开转发本机端口。
- 打开[本机清单](http://127.0.0.1:8735/abi-docs/replay/datasets)核对已加载的批次、记录数和文件 SHA-256。缺少分片时只能浏览已加载的批次，缺少上游分片时无法启用对应继承范围。摘要或记录数不符会中止加载。
- 如果缺少 Graphviz 资源，核对 [web/graph.js](web/graph.js) 引用的模块名和 `~/.cache/aidedoc/` 中现有的构建版本。浏览器在本机完成布局，无需将图发送给外部服务。

## 数据来自哪里

2026-12-20 按 EggFuse `d1369624` 的规则，从独立快照 `rwkv-ablate.Tqkt8mKg/input.sqlite` 以 `mode=ro&immutable=1` 导出。归档脚本 [offline/export.py](offline/export.py) 记录来源、发布清单、分片校验和 Higher 目标补丁处理，启动和检查均不调用它。页面中的「样本来源」提供程序摘要、分片、零起算偏移、回执及导出摘要。

| 批次 | 发布摘要前缀 | 默认可抽 | 勾选继承后可抽 | 继承自 |
|---|---|---:|---:|---|
| DS1 | `79600b67` | 18,593 | — | — |
| DS1-grid | `bfdc932f` | 224 | 18,817 | DS1 |
| DS2-P | `74145380` | 81,713 | 100,306 | DS1 |
| DS2-H | `15089a9f` | 31,712 | 132,018 | DS1、DS2-P |

DS2-H 的增量清单摘要前缀为 `30ecb03c`。GRID 是独立扩展，未进入 DS2 两版。默认列合计 132,242 条发布记录。继承列存在重叠，不能加总。早期 4,480 条基线和合并去重映射未包含在导出中。以 DS1 为例，历史合并池按 4,480 + 18,593 − 3 得到 23,070 条。页面抽样无法还原训练器的实际曝光或损失参与。

## 额外加载独立签发分片

[Fresh-EggCC 第二槽](http://127.0.0.1:8735/reference?page=dataset-quality&review=off&dataset=Fresh-EggCC&id=Fresh-EggCC.adc716410aa3a760.1&step=3&target=1) 在同一站点的单独表格抽样。这是主仓 `fdea387f` 按 EggCC 真实规则重签并回读核验的 18 条末步 Cell。2026-12-20 04:31:42（UTC+8）开始，探索与验收共 117.63 秒。与已发布的 132,242 行分开计算。无 DS 发布编号，无继承记录，缺少训练和独立验证证据。

同一目录可另放 `Fresh-EggCC.jsonl.gz`。加载时验证[签发摘要](replay/issuances.json)，在 18 条记录中逐一核对 26 个 REF，任意槽分叉 5 条，后槽分叉 2 条。只有原四份文件时，检查器会明确标出跳过的独立分片链接。离线脚本 [fresh_export.py](offline/fresh_export.py) 仅接受本次新签发的固定、完整、已静止副本。服务不使用这个脚本，也不访问数据库。

### 比较不同采样策略

[随机检查一个第三槽](http://127.0.0.1:8735/reference?page=dataset-quality&review=off&dataset=Fresh-Visible&mode=three) 会在行内直接转到第三个 REF。[固定第一槽后切换第二槽](http://127.0.0.1:8735/reference?page=dataset-quality&review=off&dataset=Fresh-Distinct&id=Fresh-Distinct.e7a21c6e8be270ef.10&step=3&target=1) 只在当前分片内查找其它真实见证。可选分片逐个校验、加载，缺失或不可抽时不使用替代样本。编号仅供本机回放定位。

| 分片 | 主项目 | 可抽记录 | 至少三槽 | 任意槽分叉 | 第二槽起分叉 | 第三槽分叉 |
|---|---|---:|---:|---:|---:|---:|
| Fresh-EggCC | fdea387f | 18 | 0 | 5 | 2 | 无分母 |
| Fresh-Feeders | 1c482af1 | 16 | 4 | 0 | 0 | 0 |
| Fresh-Visible | 08abbe55 | 18 | 7 | 2 | 0 | 0 |
| Fresh-Distinct | 08abbe55 | 21 | 6 | 6 | 2 | 0 |
| Fresh-Wave | cb7ad92c | 12 | 5 | 4 | 0 | 0 |
| Fresh-Novel | 17b9e658 | 21 | 7 | 4 | 0 | 0 |
| Fresh-Shared | 3ed2bc04 | 12 | 5 | 2 | 0 | 0 |
| Fresh-Relations | 12798d32 | 12 | 0 | 2 | 0 | 无分母 |
| Fresh-Protected | d9a4ff05 | 16 | 5 | 2 | 0 | 0 |
| Fresh-Feed64 | f960c46e | 57 | 14 | 7 | 0 | 0 |
| Fresh-Finish | 37424a4b | 16 | 5 | 4 | 2 | 0 |

[离线输入签名](offline/fresh_pins.py) 固定每次独立签发的来源和验收记录。导出结果为上表第一列后接 `.jsonl.gz`。目录之外不读样本。十一个分片共 219 条可读记录，存在跨批重复。首轮跨批核对用 `1c482af1` 重跑的原策略及四变体，要求原签发和复跑的顺序摘要相同。核对结果见质量页的「签发观察」。

### 核对去重前后留住了什么

[打开 Fresh-Finish 的配对](http://127.0.0.1:8735/reference?page=dataset-quality&review=off&dataset=Fresh-Finish&id=Fresh-Finish.fed358b4f1503a4f.1&step=3&target=1)。按顺序开启 `reserve_first`、`protect_pairs`、`finish_pair` 后，四组末槽分叉中保住一组。[保留图](web/retention.mjs) 从候选、抽中、有贡献追到签发，按前缀计，独立于按记录计数的筛选按钮。此批 16 条对首轮并集新增 0 条。请到质量页查看同预算配对及局限。

[从 Fresh-Union 抽一条](http://127.0.0.1:8735/reference?page=dataset-quality&review=off&dataset=Fresh-Union)。首轮 23 批含未单列的复跑和对照。按固定顺序对完整调用及有序祖先取首次出现，414 → 176 → 129，14 批有贡献。129 条记录与上表有重叠。28 条为三槽，34 条有分叉，只有两条能换后槽，均来自首批复跑。全部来自同一程序。未发布，未提供训练曝光和独立验证。

[离线导出器](offline/index_export.py) 按顺序接收 `kept.json` 的绝对路径与 SHA-256、原始压缩分片目录、签发摘要目录和分片目录下 `sha256.json` 的 SHA-256。核对位置、回执与原始投影后，向标准输出写 gzip 数据。只能写到仓库外的空白新目的地。站点可选加载 `Fresh-Union.jsonl.gz`。由 [inventory.py](replay/inventory.py) 比对原 bank 和零基偏移。未加载时不回退到单独分片，保留位置索引不授予训练许可。

### 比较追加复测后的快照

[从 Fresh-Expanded 抽一条](http://127.0.0.1:8735/reference?page=dataset-quality&review=off&dataset=Fresh-Expanded)。在 23 批之后追加 6 批，514 → 204 → 142，有 17 个分片贡献记录，290 个有序 REF，29 条至少三槽、37 条有任意分叉、两条可换后槽、第三槽分叉 0 条。新增 13 条中只有一条为三槽。

两份快照有重叠。站点独立加载 `Fresh-Expanded.jsonl.gz` 和 `Fresh-Union.jsonl.gz`，对照 [expanded.json](replay/expanded.json) 与 [inventory.json](replay/inventory.json)。两边分别校验、建索引，无法跨快照切换分支或继承。点[去重与分叉对照](web/inventory.mjs)里的批次切换范围，再点数字可在原表对应行随机回放。第三槽分叉只以至少三槽的记录为分母。

### 38 批复核和第三槽配对

[打开 38 批可切换 P3 的记录](http://127.0.0.1:8735/reference?page=dataset-quality&review=off&dataset=Fresh-Audit&mode=fork3)。29 批后追加一次复跑、两次元组探索、六次配对签发，642 → 266 → 165。19 份分片有保留记录。405 个有序 REF，规则 21/548。任意分叉 50/165，后槽分叉 15/165，第三槽分叉 13/52。按位置回放时对照 [audit.json](replay/audit.json)。导出和元数据由 [index_export.py](offline/index_export.py) 和 [index_metadata.py](offline/index_metadata.py) 使用同一组五个参数独立生成。两者均只向标准输出写结果。元数据随契约版本归档，`Fresh-Audit.jsonl.gz` 留在仓库外。

主仓 67f5b22e 的六个独立分片名为 `Fresh-Third1A` 到 `Fresh-Third3B`，分别追加 `.jsonl.gz`。A 沿用配对补齐，B 仅多开 `complete_third`。在[同池对照](web/third-pairs.mjs)中选择种子，抽取同侧可换 P3 的样本。三次的分叉前缀从 2、2、2 变为 5、5、4，但不同前缀从 12、12、11 减到 8、8、9。每批 24 抽，14 条签发。在前 32 批上净增 0 条。各批不能累加为独立训练样本。

### 五个父槽如何联动

[打开 P3 和 P4 的交叉核验](http://127.0.0.1:8735/reference?page=dataset-quality&review=off&dataset=Fresh-Tuples&id=Fresh-Tuples.6ae809fe6c29e6d3.4&step=4&target=1)。这次沿用 sum-divisors 原始规则，从实际菜单中优先选择元组类型和索引的生产步骤。AideDoc 在五槽调用上展示 P3、P4 的四种组合。其余三个槽位保持不变。两条原配的终图不同。第三槽可换并不意味着第四槽可以独立选择。

| 单列分片 | 主仓 | 可回放 | 至少三槽 | 第三槽可换 | 分叉前缀 / 第三槽前缀 |
|---|---|---:|---:|---:|---:|
| Fresh-Tuples | 9b2d3338 | 7 | 7 | 7 | 3 / 3 |
| Fresh-Tuples16 | 9b2d3338 | 21 | 21 | 11 | 5 / 15 |

与上面的 29 批快照分开加载。两份文件名均为分片名后接 `.jsonl.gz`。可在同一私有目录放置 `Fresh-Tuples.native.json`（签发摘要前缀 6040b8bc）。[后端](replay/native_panel.py) 核对同一 bank 的两个已签发端点及交叉拒绝，[四格组件](web/native-grid.mjs) 保留每格完整五槽和菜单分母。在 7 条签发记录中仅 6 条是配对核验的端点，另一条允许正常回放，不挂接其它样本的证据。大分片的抽样与小分片隔离。

### 单独核对 Native 的交叉拒绝

[打开 R90 的四格对照](http://127.0.0.1:8735/reference?page=dataset-quality&review=off&dataset=Fresh-Relations&id=Fresh-Relations.1bb9f77558edfae9.10&step=3&target=1)。默认格对应签发记录。另一对原配及两对交叉来自离线核验。每次点格只更新证据，不替换 Token、目标或公开图。

在分片目录中可选放置 `Fresh-Relations.native.json`，内容为主仓 `26efebbe` 对应的第二次签发摘要原件，SHA-256 前缀为 `cd3d8559`。加载时由 [native_panel.py](replay/native_panel.py) 核对完整摘要、公开菜单、前缀和正例回执。缺文件时只显示原回放，摘要或身份不符时拒绝加载。另三格不进入已签发清单、随机抽样或分叉计数。矩阵只覆盖公开域的 4/132,496，不能据此判定其他选择或模型能力。

## 质量对照与取证

在表下点「后槽分叉」「任意槽分叉」或「至少三槽」的条形，即可展开该行并抽到对应样本。分母是所选范围的发布记录数。「第三槽分叉」改用至少有三个父槽的记录数作分母。没有第三槽的范围显示无分母。勾选继承会同时调整可抽范围和分母。「最大来源占比」使用历史合并池及其中最大来源的条数，无法从本机导出重建，因而单独展示。展开版本证据，可核对[清单与顺序摘要](http://127.0.0.1:8735/abi-docs/replay/evidence)、统计时间和文件摘要。

在图中切换分支时，[分支对照](web/comparison.mjs)复核起点、规则和有序父槽前缀，再显示保持不变的槽及当前槽的前后地址。点「切回上一条」可返回对照记录。重新随机抽样会清空对照。

## 如何解释图和分叉

每条记录展示一次受监督的外层调用。可逐步查看规范动作、父槽绑定以及自动签发的 APPLY。图只绘制公开端口及已知等价关系，绑定期间变化的是焦点和已选参数。目标 Δ 用事后标签叠加输出，不补全 Native 后继快照。图中 E 编号只在当前记录内有意义。

同一程序、初态、先前请求、调用类型、规则和有序父槽前缀下，下一槽出现至少两个版本化地址才计分叉。Higher 的规则身份包含模板和布局。服务按所选发布范围计算后继。其他分支来自共享此前缀的真实记录，未枚举所有 Native 合法选项，也未验证目标切换。

| 抽样条件 | 计入分母的记录 |
|---|---|
| `all` | 选定范围的全部发布记录 |
| `fork` | 至少一个父槽出现分叉 |
| `late` | 第二槽或之后至少一个父槽出现分叉 |
| `three` | 至少有三个父槽 |
| `fork3` | 固定前两槽后第三槽有至少两个地址 |

每条符合条件的记录只计一次，抽样等概率，连续抽取时有其他可选记录便跳过当前记录。手动切换分支按地址定位另一条记录，后续槽的分叉情况可能随之变化。复制链接可复看指定记录和步骤。

## 维护入口

[项目结构](http://127.0.0.1:8735/reference?page=project-map&review=off) 从一条真实分叉追到主项目和本机回放源码。[契约导航测试](tests/test_catalog.py) 检查当前版本的站内链接，以及每份契约能否从总览到达。

| 变更内容 | 从这里开始 | 职责 |
|---|---|---|
| 启动与站点接入 | [server.py](server.py) 和 [replay/portal.py](replay/portal.py) | 命令行启动 AideDoc，适配器只装饰 ABI 阅读页，保持 API 阅读页原样。 |
| 发布与继承 | [清单](replay/catalog.json) 和 [校验器](replay/releases.py) | 每批的发布量、合并池大小、摘要、祖先写在同一条声明中。先验文件摘要，再解析同一份字节。 |
| 分叉统计和抽取 | [replay/samples.py](replay/samples.py) | 构建作用域索引。随机抽取和候选列表共用相同的前缀与记录范围。 |
| 回放数据结构 | [replay/projection.py](replay/projection.py) | 生成 `frames`、`groups` 和 Token 引用，分开公开端口与事后目标。 |
| 页内交互 | [web/inline.js](web/inline.js)、[web/explorer.js](web/explorer.js)、[web/token-sequence.js](web/token-sequence.js) | 负责按行挂载、抽样和逐步播放。样式与键盘操作局限于各自的 Shadow DOM。 |
| 图渲染 | [web/graph-panel.js](web/graph-panel.js)、[web/graph-layout.mjs](web/graph-layout.mjs)、[web/graph.js](web/graph.js) | 画布交互、可见邻域选择、Web Worker 布局各自独立。折叠图形不改变候选列表。 |
| 导出与核验 | [offline/export.py](offline/export.py) 和 [check.py](check.py) | 离线导出脚本独立存档。检查命令读取已有导出和当前版本契约，无需导入 AideDoc 或离线导出脚本。 |

浏览器沿用 `/abi-docs/replay/` 下的资源地址。只有 [适配器](replay/portal.py) 明确列出的文件可从 `web/` 读取。`GET /abi-docs/replay/datasets` 返回本批 `own` 和可用的继承范围 `combined`。`GET /abi-docs/replay/sample?scope=DS1-grid&mode=late` 返回一条记录。继承范围用编码后的后缀 `%2B`，如 `scope=DS2-H%2B`。

## 回归检查

下面的测试从仓库根目录运行。它们使用内存中的请求与测试数据，无需本机样本、网络或监听端口。

```sh
(
  cd docs/abi-explorer || exit 1
  "$HOME/.local/share/uv/tools/aidedoc/bin/python" -B -m unittest discover -s tests
  node --test tests/*.test.mjs
)
```

新增发布版时，同步更新发布声明、[全量检查](check.py) 和 [质量表](../abi-contracts/dataset-quality.json)，保留历史版本。使用已有导出执行上方的全量校验，再执行 `aidedoc check`，从总览核对每个抽样入口、固定分支和来源面板。

## 先看新祖先，再看分叉

[三组跨批对照](http://127.0.0.1:8735/reference?page=dataset-quality&review=off) 沿用同一站点。Fresh-U1A 至 Fresh-U3B 从每批全部签发行抽取。A、B 共用固定的 165 个祖先摘要。单批清单外数量不排除和其他新批次重复。只有同一对的候选摘要、逐抽成本摘要、来源、版本与实际抽数一致时，才显示对应卡片。

- Fresh-Control 和 Fresh-Unseen 以固定 39 批为起点，各追加三批，净增 11 和 27 条。9 条重合。
- [Fresh-Combined45](http://127.0.0.1:8735/reference?page=dataset-quality&review=off&dataset=Fresh-Combined45) 合并六批后保留 194 条。[切换 P3](http://127.0.0.1:8735/reference?page=dataset-quality&review=off&dataset=Fresh-Combined45&mode=fork3) 仍只有 13 条。重叠快照不能相加。单独测试的 Mini 因缺少可见外部 REF 无可抽取样本。
- [签发记录](replay/issuances.json) 只携带清单的世界、Native、首见顺序摘要与数量。逐条祖先键只在离线侧复核。[投影导出](offline/index_metadata.py) 与 [去重范围](replay/inventory.py) 使用同一签发位置。新增 [普通对照](replay/control42.json)、[优先未见祖先](replay/unseen42.json) 与 [合并](replay/combined45.json) 三份索引。保留原发布清单、抽样范围和历史页面。这些索引不代表模型曝光。

## 对照同一个 Get 的两种 P4 来源

在数据质量页打开[直达样本](http://127.0.0.1:8735/reference?page=dataset-quality&review=off&dataset=Fresh-Direct&id=Fresh-Direct.f85686f1ab89ca01.14&step=4&target=1)和[递推样本](http://127.0.0.1:8735/reference?page=dataset-quality&review=off&dataset=Fresh-Tail&id=Fresh-Tail.621b3103964a8b5a.1&step=4&target=1)。两条记录都选了 P3 (1,26,1)。直达记录的 P4 由 R518 发布，递推记录由 R543 发布。两条记录的时钟和公开帧不同。

1. 关闭「目标 Δ」，先只看当前 P3 和已绑定的前两槽。再开启目标，查看[地址提示](web/tuple-hints.mjs)。提示使用事后目标，只供读图，隐藏的 i64 下标不会参与比较。
2. 点第三槽的另一条分支，在同一页查看另一条真实记录。点「切回」返回。点击交叉表的拒绝格，查看该组历史内的 [Native 回执](replay/native_panel.py)。跨历史不做交换。
3. 对比[按原顺序追加](http://127.0.0.1:8735/reference?page=dataset-quality&review=off&dataset=Fresh-Append47&mode=fork3)和[优先保留两条路径](http://127.0.0.1:8735/reference?page=dataset-quality&review=off&dataset=Fresh-Routes&mode=fork3)。两者均有 210 个相同的有序祖先，前者保留 29 条可换第三槽的历史，后者保留 39 条。两者互相重叠，均未用于训练。

[首见顺序](replay/append47.json)和[调整顺序](replay/routes47.json)只记录静态回放所需的索引与统计。样本内容、原始签发回执和完整轨迹保留在独立目录，未放入站点仓库。

## 核对联合约束与捷径

在[语料质量页](http://127.0.0.1:8735/reference?page=dataset-quality&review=off)切换 R518 的 P1，展开原始八格表，查看成功格如何从 (134,355) 移到 (200,359)。表来自 35f9b7f7 第 1 组，不调用 Native。前端从完整八格计算受检子域的 J。缺格、重复、未决或下标越界时保留原表，不补答案。四格回放仍需先通过原回执校验，点击格子可查看固定一槽后的正例选项。

[指标手册](http://127.0.0.1:8735/reference?page=metrics&review=off)可搜索 ds_joint_support、ds_cross_support 和 ds_archive_choices。离线计算位于主项目 cbc4c22d，定义与分母见主仓 docs/CORPUS_QUALITY.md。更新数据时保留旧版页面，重新核实签发顺序清单、回放摘要和每个格子的菜单下标、末步贡献及拒绝原因。同时更新 tests/joint-cube.test.mjs 的回执对照。举例用的受检子域不能扩展到全部发布记录或当作模型成绩。
