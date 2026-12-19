import { branchChange, mountComparison } from './comparison.mjs'
import { mountRetention } from './retention.mjs'
import { mountSequence } from './token-sequence.js'

// Settings belong to the signed shard. The viewer's current random draw is independent.
export function samplingInfo(request) {
  if (!request) return { inline: '', sections: [] }
  const { prefix, eligibility, prefer_novel, coverage_seed, cross_checks, draws } = request
  const priority = typeof prefer_novel === 'boolean' ? (prefer_novel ? '开' : '关') : null
  const inline = [
    prefix && '前缀 ' + prefix,
    eligibility && '筛选 ' + eligibility,
    priority && '新祖先优先 ' + priority,
    request.reserve_first && '预留配对',
    request.protect_pairs && '保护配对祖先',
    request.finish_pair && '补齐已选配对',
    coverage_seed != null && '覆盖种子 ' + coverage_seed,
    cross_checks != null && '交叉检查请求上限 ' + cross_checks + ' 组',
  ]
    .filter(Boolean)
    .join('　·　')
  const strategy = [
    '前缀策略 prefix　' + (prefix ?? '未记录'),
    '候选筛选 eligibility　' + (eligibility ?? '未记录'),
    '同成本优先选新祖先 prefer_novel　' + (priority ?? '未记录'),
    '覆盖种子 coverage_seed　' + (coverage_seed ?? '未记录'),
  ]
  for (const [key, title] of [
    ['reserve_first', '优先满足配对预留'],
    ['protect_pairs', '延后使用配对祖先'],
    ['finish_pair', '优先补齐已开始的配对'],
    ['cross_panel', '展开二选一组合'],
  ]) {
    if (typeof request[key] === 'boolean')
      strategy.push(title + ' ' + key + '　' + (request[key] ? '开' : '关'))
  }
  if (draws != null) strategy.push('计划抽取 draws　' + draws + ' 条路径')
  const sections = [['签发时的采样配置', strategy.join('\n')]]
  if (cross_checks != null) {
    sections.push([
      'Native 交叉检查',
      '请求上限 cross_checks　' +
        cross_checks +
        ' 组\n不能从上限推算成功数。实际尝试组数见 attempted，确认拒绝组数见 confirmed_rejections。',
    ])
  }
  return { inline, sections }
}

// Order the axes by the public menu indices. The signed combination can occupy any corner.
export function nativeGrid(panel, signedRefs) {
  const { choices, outcomes, sha256 } = panel ?? {}
  const digest = (s) => typeof s === 'string' && /^[0-9a-f]{64}$/.test(s)
  const pair = (a) => Array.isArray(a) && a.length === 2
  if (
    !digest(sha256) ||
    !Number.isSafeInteger(choices) ||
    choices < 2 ||
    !Number.isSafeInteger(choices ** 2) ||
    !pair(signedRefs) ||
    !Array.isArray(outcomes) ||
    outcomes.length !== 4
  ) {
    return null
  }

  const axes = [new Map(), new Map()]
  const cells = new Map()
  for (const cell of outcomes) {
    if (
      !pair(cell?.ids) ||
      !pair(cell.refs) ||
      typeof cell.accepted !== 'boolean' ||
      !Number.isFinite(cell.credit) ||
      !digest(cell.final)
    ) {
      return null
    }
    for (const i of [0, 1]) {
      const id = cell.ids[i],
        ref = cell.refs[i],
        axis = axes[i]
      if (!Number.isSafeInteger(id) || id < 0 || id >= choices) return null
      if (typeof ref !== 'string' || !ref) return null
      if (axis.has(id) && axis.get(id) !== ref) return null
      axis.set(id, ref)
    }
    cells.set(cell.ids.join(','), cell)
  }
  const signed = outcomes[0]
  if (
    !signed.accepted ||
    signed.refs.some((ref, i) => ref !== signedRefs[i]) ||
    cells.size !== 4 ||
    axes.some((axis) => axis.size !== 2 || new Set(axis.values()).size !== 2)
  ) {
    return null
  }
  // Only display fixed-final controls. Do not infer the result from the cell position.
  for (const cell of outcomes) {
    const swapped = (cell.ids[0] === signed.ids[0]) !== (cell.ids[1] === signed.ids[1])
    if (swapped && (cell.accepted || cell.credit !== 0)) return null
    if (!swapped && (!cell.accepted || cell.credit <= 0 || cell.final !== signed.final)) return null
  }
  const [rows, columns] = axes.map((axis) => [...axis.keys()].sort((a, b) => a - b))
  return {
    signed,
    rows,
    columns,
    cells: rows.map((r) => columns.map((c) => cells.get(r + ',' + c))),
    total: choices ** 2,
  }
}

// A cell selection changes only this evidence card. It never selects a replay branch.
export function showNativePanel(root, item) {
  const panel = root.getElementById('nativePanel')
  const coverage = root.getElementById('nativeCoverage')
  const grid = root.getElementById('nativeGrid')
  const detail = root.getElementById('nativeDetail')
  panel.hidden = true
  grid.replaceChildren()
  detail.replaceChildren()
  coverage.replaceChildren()
  const matrix = nativeGrid(item.nativePanel, item.source.refs)
  if (!matrix) return

  const el = (tag, text = '') => {
    const node = panel.ownerDocument.createElement(tag)
    node.textContent = text
    return node
  }
  const header = (scope, label) => {
    const th = el('th', label)
    th.scope = scope
    return th
  }
  const { signed, rows, columns, cells, total } = matrix
  coverage.append(
    el('b', '4 / ' + total.toLocaleString('en-US')),
    ' 种组合已核验（' + item.nativePanel.choices + '²）',
  )
  const headings = el('tr')
  headings.append(el('th', '菜单'), ...columns.map((c) => header('col', 'P2 · ' + c)))
  grid.append(headings)
  let active
  rows.forEach((r, i) => {
    const row = el('tr')
    row.append(header('row', 'P1 · ' + r))
    cells[i].forEach((cell, j) => {
      const td = el('td')
      const button = el('button', cell.accepted ? '✓ 成功' : '× 拒绝')
      const kind = cell.accepted ? '成功' : 'Binding 拒绝'
      button.type = 'button'
      button.className = cell.accepted ? 'accepted' : 'rejected'
      button.setAttribute('aria-label', 'P1 ' + r + '，P2 ' + columns[j] + '，' + kind)
      button.setAttribute('aria-pressed', 'false')
      button.onclick = () => {
        active?.setAttribute('aria-pressed', 'false')
        button.setAttribute('aria-pressed', 'true')
        active = button
        const changed = cell.ids[0] === signed.ids[0] ? 'P2' : 'P1'
        const label = cell === signed ? '当前签发' : cell.accepted ? '另一正例' : '交换 ' + changed
        const status = el('strong', label + ' · ' + kind)
        status.className = button.className
        const head = el('div')
        head.append(status, el('span', '末步贡献 ' + cell.credit))
        const refs = el('div')
        refs.append(...cell.refs.map((ref, k) => el('code', 'P' + (k + 1) + ' ' + ref)))
        const final = el('code', cell.final.slice(0, 12))
        final.title = cell.final
        const caption = el('p', '终图 ')
        caption.append(final)
        if (cell !== signed && cell.final === signed.final) caption.append(' · 与签发终图相同')
        detail.replaceChildren(head, refs, caption)
      }
      if (cell === signed) button.onclick()
      td.append(button)
      row.append(td)
    })
    grid.append(row)
  })
  panel.hidden = false
}

export function mountReplay(root, params, meta, close) {
  const $ = (id) => root.getElementById(id)
  const ds = params.get('dataset')
  const inventory = meta[ds]?.inventory
  const issuance = meta[ds]?.issuance
  const fresh = issuance || inventory
  const sampling = samplingInfo(issuance?.request)
  mountRetention($('retention'), issuance?.retention)
  const controller = new AbortController()
  const { signal } = controller
  let sampleURL = ''
  $('close').onclick = close

  const put = (id, v) => {
    $(id).textContent = v
  }
  put('title', ds + '　样本回放')
  const fmt = (n) => n.toLocaleString('en-US')
  const el = (tag, text = '', cls = '') => {
    const n = document.createElement(tag)
    n.textContent = text
    n.className = cls
    return n
  }

  let item,
    pending = 0
  const switchBranch = (id, slot) => load(id, null, slot)
  const compare = mountComparison(root, switchBranch)
  const sequence = mountSequence($('sample'), {
    onBranch: switchBranch,
    onChange: syncURL,
    view: ['near', 'all'].includes(params.get('graph')) ? params.get('graph') : 'focus',
    target: params.get('target') === '1',
  })
  root.addEventListener(
    'keydown',
    (event) => {
      if (!$('dialog').open && !$('nativePanel').contains(event.target)) sequence.handleKey(event)
    },
    { signal },
  )
  const combined = () => !!meta[ds].combined && $('combined').checked
  const scope = () => ds + (combined() ? '+' : '')
  const filter = () => $('filter').value
  const counts = () => ({
    ...meta[ds][combined() ? 'combined' : 'own'],
    ...meta[ds][combined() ? 'shapeCombined' : 'shapeOwn'],
  })
  const available = () => counts()[filter()]
  function openInfo(title, sections) {
    sequence.stop()
    put('dialoghead', title)
    $('dialogbody').replaceChildren(
      ...sections.map(([heading, desc]) => {
        const p = el('p')
        p.append(el('strong', heading), document.createTextNode(desc))
        return p
      }),
    )
    $('dialog').showModal()
  }
  $('info').onclick = () =>
    openInfo('如何读图', [
      [
        '抽样范围',
        inventory
          ? '在筛选范围内等概率抽取保留位置，连续抽样时有其他候选就跳过当前记录。保留原始分片、回执和零基序号。不同策略和代码版本均来自一个程序，未发布，未提供训练曝光。'
          : issuance
            ? '在当前独立分片内随机抽取一条已核验记录。连续抽取时跳过当前记录。此分片尚未发布，没有合并池或继承范围。签发记录不提供训练曝光数据。'
            : '默认在本版发布库或新增分片中等概率抽取一条训练视图。连续抽样跳过当前记录。筛选只限定随机抽取。切换分支可以进入同一范围内的其他记录。勾选继承后也包含父版本的发布分片。这里没有早期 4,480 条基线和合并时的去重映射。',
      ],
      [
        'Token 与时序',
        '按掩码定位一次受监督的外层调用，顺序来自规范 choices。点选某个端口时，绿色表示正在读的地址，紫色表示此前绑定的参数。APPLY 自动签发。选择参数不会每步改写 E-graph。',
      ],
      [
        '图怎么看',
        'Binding 虚线标注参数选择，实线表示算子的输入。带 E 编号的虚线框内是同一等价类，箭头和边上的序号指向参数类及槽号。E 编号仅在当前样本内有意义。未公开的标量和等价关系不会补写。目标 Δ 叠加的是归档的目标输出，未提供完整后继快照。',
      ],
      [
        '自动聚焦',
        '保留当前引用和已绑定端口，优先展示最多 3 个其他分支及附近的参数、同类项和消费者。列表可切换所有实测分支。目标 Δ 较多时优先显示相关行。扩展或全图查看所有目标。省略号表示折叠的邻居或缩写地址。点击节点可固定焦点，扩展一层或切到全图可检查上下文。按住 ⌘ 或 Ctrl 滚轮缩放，拖动平移。',
      ],
      [
        'Binding 分叉',
        '观察同一程序、初态、先前请求、Recipe 与已选父槽下的不同下一地址。点选另一个地址会打开一条对应的完整见证。对照条标出改动的槽位，可以切回上一条记录。数量只描述当前抽样范围中的记录，无法证明所有合法选择或目标切换。',
      ],
      [
        '操作',
        '← 和 → 切换步骤。空格播放或暂停。按 Esc 退出全屏。复制链接可在这台电脑恢复样本和选中的步骤。',
      ],
    ])
  $('source').onclick = () => {
    const s = item.source,
      m = meta[item.dataset]
    openInfo('样本来源', [
      [
        item.dataset + ' · ' + m.label + ' · ' + (fresh ? s.bank.slice(0, 8) : m.release),
        item.id + '\n训练角色 train，分片内偏移从 0 计。',
      ],
      [
        '核对范围',
        fresh
          ? '源码 ' +
            s.revision.slice(0, 8) +
            ' · 原始 EggCC sum-divisors · 本条探索种子 ' +
            s.mine_seed +
            '\n签发时已通过 Native 重放。此处只读已核验分片，序号从 0 计。独立验证和训练曝光均未记录。'
          : '离线快照 rwkv-ablate.Tqkt8mKg/input.sqlite · 源码 d1369624\n来自发布记录的规范动作与匿名等价类投影。未执行模型或重新回放 Native。',
      ],
      ...(inventory
        ? [
            [
              '跨批去重',
              inventory.studies +
                ' 批 · ' +
                inventory.counts.raw_issued +
                ' 条签发 → ' +
                inventory.counts.unique_cells +
                ' 条不同调用 → ' +
                inventory.counts.dual_unique +
                ' 个不同祖先',
            ],
            ['原分片签发摘要', item.origin.summary],
            ['保留位置索引 SHA-256', inventory.index],
            ['跨批首见顺序', inventory.order],
          ]
        : []),
      ...(inventory ? samplingInfo(item.origin.request) : sampling).sections,
      ...($('nativePanel').hidden ? [] : [['Native 交叉核验 SHA-256', item.nativePanel.sha256]]),
      ['程序 SHA-256', s.program],
      ['公开起点', s.group],
      [
        '调用',
        s.kind + ' · Run ' + s.run + ' · tape[' + s.ordinal + ']\nRecipe ' + s.recipe + ' · ' + s.rule,
      ],
      ['Bank', s.bank],
      ['Part · ' + s.offset, s.part],
      ...(s.overlay ? [['Overlay', s.overlay]] : []),
      ['Receipt', s.receipt],
      ...(fresh
        ? [
            ...(issuance?.summary ? [['签发摘要 SHA-256', issuance.summary]] : []),
            ['签发证据', s.evidence],
            ['目标顺序', s.order],
            ['原始程序与初态', s.world],
            ['具名重放', s.publication],
            ['前缀回执', s.prefix_receipt],
            ['公开菜单投影', s.public_digest],
            ['有序监督动作', s.label],
          ]
        : []),
      ['本机导出 SHA-256', m.sha256],
    ])
  }
  function showError(text) {
    $('status').hidden = !text
    put('status', text)
  }
  async function json(url) {
    const r = await fetch(url, { cache: 'no-store', signal })
    if (!r.ok) throw Error('找不到对应的样本或分片。请核对本机导出。')
    return r.json()
  }
  function syncURL({ position, mode, target }) {
    const q = new URLSearchParams({
      page: 'dataset-quality',
      review: 'off',
      dataset: ds,
      mode: filter(),
      id: item.id,
      step: position + 1,
      graph: mode,
    })
    if (combined()) q.set('inherit', '1')
    if (target) q.set('target', '1')
    sampleURL = new URL('/reference?' + q, location.origin).href
  }
  function toolbar() {
    $('include').hidden = !meta[ds].combined
    $('combined').disabled = !meta[ds].combined
    const sizes = counts()
    for (const opt of $('filter').options) {
      opt.dataset.label ??= opt.textContent
      opt.disabled = !(sizes[opt.value] > 0)
      opt.textContent =
        opt.dataset.label + ' · ' + (sizes[opt.value] == null ? '缺测' : fmt(sizes[opt.value]))
    }
    $('draw').disabled = !(available() > 0)
    const range = combined() ? '含继承' : meta[ds].label
    const active = filter()
    const denominator = active === 'fork3' ? sizes.three : sizes.all
    const label = active === 'fork3' ? ' 个至少三槽的样本中' : ' 条记录中'
    const quantity = fmt(denominator) + label + '可抽 ' + fmt(available()) + ' 条'
    put(
      'note',
      inventory
        ? '跨批去重　' + quantity + '　·　同一母程序　·　未发布'
        : issuance
          ? '独立签发　' + quantity + '　·　未发布'
          : range + '　' + quantity + '　·　合并池 ' + fmt(meta[ds].pool) + ' 条',
    )
  }
  async function load(uid = '', step = null, slot = null) {
    sequence.stop()
    const request = ++pending
    toolbar()
    $('sample').inert = true
    showError('')
    if (!available() && !uid) {
      $('sample').hidden = true
      showError('这个范围没有符合条件的样本，请切换抽样范围。')
      return
    }
    const q = new URLSearchParams({ scope: scope(), mode: filter(), exclude: item?.id || '' })
    if (uid) q.set('id', uid)
    try {
      const res = await json('/abi-docs/replay/sample?' + q)
      if (pending !== request) return
      const change = slot == null ? null : branchChange(item, res, slot)
      if (slot != null && !change) throw Error('新记录与原来的绑定前缀不符。')
      compare(change)
      item = res
      showNativePanel(root, item)

      $('sample').inert = false
      $('sample').hidden = false
      put('who', item.dataset + '   /   ' + item.title)
      put(
        'detail',
        item.source.kind + '   ·   Run ' + item.source.run + '   ·   ' + item.source.receipt.slice(0, 10),
      )
      put(
        'provenance',
        '来源  ·  ' +
          item.dataset +
          '  /  ' +
          (fresh ? '签发 ' + item.source.bank.slice(0, 8) : meta[item.dataset].release) +
          '  ·  ' +
          item.source.part.slice(0, 10) +
          ' #' +
          item.source.offset +
          '　　训练视图，非抽样日志。仅展示当前调用的公开端口和目标投影，等价类编号限本样本。',
      )
      const context = inventory ? samplingInfo(item.origin.request) : sampling
      if (context.inline) {
        $('provenance').prepend(el('strong', '签发配置　'), document.createTextNode(context.inline), el('br'))
      }

      const selected = filter()
      if (step == null && slot == null && ['three', 'fork3'].includes(selected)) {
        const third = item.groups[0].tokens.findIndex((t) => t.slot === 3)
        if (third >= 0) step = third
      }
      sequence.display(item, step, slot)
    } catch (e) {
      if (pending === request) {
        $('sample').inert = false
        $('sample').hidden = slot == null
        showError(e.message)
      }
    }
  }

  $('draw').onclick = () => load()
  $('combined').onchange = () => {
    if (!available()) $('filter').value = 'all'
    load()
  }
  $('filter').onchange = () => load()

  $('share').onclick = async () => {
    try {
      await navigator.clipboard.writeText(sampleURL)
      put('share', '已复制')
      setTimeout(() => put('share', '复制链接'), 1800)
    } catch {
      openInfo('样本链接', [['复制下方地址', sampleURL]])
    }
  }

  function dispose() {
    ++pending
    controller.abort()
    sequence.dispose()
  }
  if (!Object.hasOwn(meta, ds) || (params.get('inherit') === '1' && !meta[ds].combined)) {
    showError('本机没有该版完整的已核验分片，无法抽样。')
    $('filter').disabled = $('combined').disabled = true
    return { dispose }
  }
  $('combined').checked = params.get('inherit') === '1'
  if (['late', 'fork', 'all', 'three', 'fork3'].includes(params.get('mode')))
    $('filter').value = params.get('mode')
  load(params.get('id') || '', params.has('step') ? Number(params.get('step')) - 1 : null)
  return { dispose }
}
