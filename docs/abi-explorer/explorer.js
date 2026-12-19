import { mountSequence } from './token-sequence.js'
const $ = (id) => document.getElementById(id)
const put = (id, v) => {
  $(id).textContent = v
}
const fmt = (n) => n.toLocaleString('en-US')
const el = (tag, text = '', cls = '') => {
  const n = document.createElement(tag)
  n.textContent = text
  n.className = cls
  return n
}

let meta,
  ds,
  item,
  pending = 0
const params = new URL(location.href).searchParams
const sequence = mountSequence($('sample'), {
  onBranch: (id, slot) => load(id, null, slot),
  onChange: syncURL,
  view: ['near', 'all'].includes(params.get('view')) ? params.get('view') : 'focus',
  target: params.get('target') === '1',
})
document.addEventListener('keydown', (event) => {
  if (!$('dialog').open) sequence.handleKey(event)
})
const combined = () => !!meta[ds].combined && $('combined').checked
const scope = () => ds + (combined() ? '+' : '')
const filter = () => $('filter').value
const available = () => meta[ds][combined() ? 'combined' : 'own'][filter()]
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
      '默认在本版发布库或新增分片中等概率抽取一条训练视图。连续抽样跳过当前记录。筛选只限定随机抽取。切换分支可以进入同一范围内的其他记录。勾选继承后也包含父版本的发布分片。这里没有早期 4,480 条基线和合并时的去重映射。',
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
      '保留当前引用和已绑定端口，优先展示最多 3 个其他分支及附近的参数、同类项和消费者。列表可切换所有实测分支。目标 Δ 较多时优先显示相关行。扩展或全图查看所有目标。省略号表示折叠的邻居或缩写地址。点击节点可固定焦点，扩展一层或切到全图可检查上下文。滚轮缩放，拖动平移。',
    ],
    [
      'Binding 分叉',
      '观察同一程序、初态、先前请求、Recipe 与已选父槽下的不同下一地址。点选另一个地址会打开一条对应的完整见证。数量只描述选定发布范围中的记录，无法证明所有合法选择或目标切换。',
    ],
    ['操作', '← 和 → 切换步骤。空格播放或暂停。按 Esc 退出全屏。复制链接可在这台电脑恢复样本和选中的步骤。'],
  ])
$('source').onclick = () => {
  const s = item.source,
    m = meta[item.dataset]
  openInfo('样本来源', [
    [
      item.dataset + ' · ' + m.label + ' · ' + m.release,
      item.id + '\n训练角色 train，发布分片内偏移从 0 计。',
    ],
    [
      '核对范围',
      '离线快照 rwkv-ablate.Tqkt8mKg/input.sqlite · 源码 d1369624\n来自发布记录的规范动作与匿名等价类投影。未执行模型或重新回放 Native。',
    ],
    ['程序 SHA-256', s.program],
    ['公开起点', s.group],
    ['调用', s.kind + ' · Run ' + s.run + ' · tape[' + s.ordinal + ']\nRecipe ' + s.recipe + ' · ' + s.rule],
    ['Bank', s.bank],
    ['Part · ' + s.offset, s.part],
    ...(s.overlay ? [['Overlay', s.overlay]] : []),
    ['Receipt', s.receipt],
    ['本机发布导出 SHA-256', m.sha256],
  ])
}
function showError(text) {
  $('status').hidden = !text
  put('status', text)
}
async function json(url) {
  const r = await fetch(url, { cache: 'no-store' })
  if (!r.ok) throw Error('找不到对应的样本或分片。请核对本机导出。')
  return r.json()
}
function syncURL({ position, mode, target }) {
  const q = new URLSearchParams({ dataset: ds, mode: filter(), id: item.id, step: position + 1, view: mode })
  if (combined()) q.set('inherit', '1')
  if (target) q.set('target', '1')
  history.replaceState(null, '', '/abi-docs/samples?' + q)
}
function toolbar() {
  $('datasets').replaceChildren()
  for (const [name, info] of Object.entries(meta)) {
    const b = el('button')
    b.setAttribute('aria-pressed', String(name === ds))
    b.append(el('strong', name), el('b', fmt(info.count)), el('small', info.label + '　·　' + info.release))
    b.onclick = () => {
      ds = name
      $('combined').checked = false
      load()
    }
    $('datasets').append(b)
  }
  $('include').hidden = !meta[ds].combined
  $('combined').disabled = !meta[ds].combined
  $('draw').disabled = available() === 0
  const range = combined() ? '含继承' : meta[ds].label
  put(
    'note',
    ds + ' · ' + range + '可抽 ' + fmt(available()) + ' 条　/　合并池 ' + fmt(meta[ds].pool) + ' 条',
  )
}
async function load(uid = '', step = null, slot = null) {
  sequence.stop()
  const request = ++pending
  toolbar()
  showError('')
  if (!available()) {
    $('sample').hidden = true
    showError('这个范围没有符合条件的样本，请切换抽样范围。')
    return
  }
  const q = new URLSearchParams({ scope: scope(), mode: filter(), exclude: item?.id || '' })
  if (uid) q.set('id', uid)
  try {
    const res = await json('/api/sample?' + q)
    if (pending !== request) return
    item = res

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
        meta[item.dataset].release +
        '  ·  ' +
        item.source.part.slice(0, 10) +
        ' #' +
        item.source.offset +
        '　　训练视图，非抽样日志。仅展示当前调用的公开端口和目标投影，等价类编号限本样本。',
    )

    sequence.display(item, step, slot)
  } catch (e) {
    if (pending === request) {
      $('sample').hidden = true
      showError(e.message)
    }
  }
}

$('draw').onclick = () => load()
$('combined').onchange = $('filter').onchange = () => load()

$('share').onclick = async () => {
  try {
    await navigator.clipboard.writeText(location.href)
    put('share', '已复制')
    setTimeout(() => put('share', '复制链接'), 1800)
  } catch {
    openInfo('样本链接', [['复制下方地址', location.href]])
  }
}

try {
  meta = await json('/api/datasets')
  if (!Object.keys(meta).length) throw Error('本机未找到通过校验的样本导出。')
  ds = Object.hasOwn(meta, params.get('dataset'))
    ? params.get('dataset')
    : 'DS1-grid' in meta
      ? 'DS1-grid'
      : Object.keys(meta)[0]
  if (
    (params.has('dataset') && params.get('dataset') !== ds) ||
    (params.get('inherit') === '1' && !meta[ds].combined)
  ) {
    toolbar()
    throw Error('该发布范围在本机不完整。请选择其他可用范围。')
  }
  $('combined').checked = params.get('inherit') === '1'
  if (['late', 'fork', 'all'].includes(params.get('mode'))) $('filter').value = params.get('mode')
  await load(params.get('id') || '', Number(params.get('step')) - 1)
} catch (e) {
  showError(e.message)
}
