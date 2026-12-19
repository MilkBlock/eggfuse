// The three tuples studies vary complete_third within a coverage seed.
// A later-slot draw may fork only at P4 or P5. Only the replay index counts P3 rows.
const count = (n) => Number.isSafeInteger(n) && n >= 0

function side(meta, name, enabled) {
  const issue = meta?.issuance
  if (issue?.request?.complete_third !== enabled) return null
  const { issued, positions, draws, third, request } = issue
  const { prefixes, branching } = third ?? {}
  const { three, fork3 } = meta.shapeOwn ?? {}
  if (
    ![issued, positions, prefixes, branching, three, fork3, draws?.fork, draws?.late].every(count) ||
    !prefixes || positions < issued || draws.all !== issued ||
    !count(request.draws) || issued > request.draws ||
    issued !== issue.arity?.[5] || three !== issued ||
    (meta.count !== undefined && meta.count !== issued) ||
    (meta.own && meta.own.all !== issued) ||
    branching > prefixes || 2 * branching > fork3 ||
    (!branching && fork3) || fork3 + prefixes - branching > three ||
    fork3 > draws.late || draws.late > draws.fork || draws.fork > issued ||
    !count(request.coverage_seed) || !count(request.seed)
  ) return null
  return { name, prefixes, branching, fork3, issued, positions }
}

export function thirdPair(index, number) {
  if (![1, 2, 3].includes(number)) return null
  const name = 'Fresh-Third' + number
  const a = side(index?.[name + 'A'], name + 'A', false)
  const b = side(index?.[name + 'B'], name + 'B', true)
  if (!a || !b) return null
  const left = index[a.name].issuance
  const right = index[b.name].issuance
  const request = left.request
  if (
    !left.program || left.program !== right.program ||
    !left.revision || left.revision !== right.revision ||
    request.program !== 'sum-divisors' || request.prefix !== 'tuples' || request.finish_pair !== true ||
    Object.keys(request).length !== Object.keys(right.request).length ||
    Object.keys(request).some((k) => k !== 'complete_third' && request[k] !== right.request[k])
  ) return null
  return { seed: request.coverage_seed, a, b }
}

function delta(n) {
  return n > 0 ? '+' + n : n < 0 ? '−' + -n : '持平'
}

export function mountThirdPairs(table, index, draw) {
  const anchors = new Map([...table.querySelectorAll('a.egg-draw')].map((a) => [a.dataset.eggDataset, a]))
  const pairs = [1, 2, 3]
    .map((number) => thirdPair(index, number))
    .filter((p) => p && anchors.has(p.a.name) && anchors.has(p.b.name))
  if (!pairs.length) return

  function node(tag, css, text = '') {
    const element = table.ownerDocument.createElement(tag)
    element.className = css
    element.textContent = text
    return element
  }

  const section = node('section', 'egg-quality egg-third')
  section.setAttribute('aria-label', '第三槽补全配对对照')
  const head = node('div', 'eq-head')
  const tabs = node('div', 'eq-tabs')
  tabs.setAttribute('role', 'group')
  tabs.setAttribute('aria-label', '覆盖种子')
  head.append(node('strong', 'eq-title', '第三槽优先'), node('span', 'et-caption', '覆盖种子'), tabs)
  const panel = node('div', 'et-panel')
  panel.setAttribute('aria-live', 'polite')
  section.append(head, panel)

  function card(d, label, scale) {
    const box = node('div', 'et-side')
    const title = node('div', 'et-title')
    title.append(node('strong', '', label), node('span', 'et-caption', '含上下文 ' + d.positions + ' 个位置'))
    const value = node('div', 'et-value')
    value.append(node('b', '', d.branching + ' / ' + d.prefixes), node('span', 'et-caption', '分叉前缀 / 不同前缀'))
    const strip = node('div', 'et-strip')
    strip.setAttribute('aria-hidden', 'true')
    strip.style.gridTemplateColumns = 'repeat(' + scale + ', minmax(0, 1fr))'
    for (let i = 0; i < d.prefixes; i++) strip.append(node('span', i < d.branching ? 'et-fork' : ''))
    const button = node('button', 'et-draw', d.fork3 ? '抽取 P3 分叉 ↴' : '无 P3 分叉')
    button.type = 'button'
    button.disabled = !d.fork3
    const fraction = d.fork3 + ' / ' + d.issued
    button.append(node('span', '', '可换记录 / 签发　' + fraction))
    button.setAttribute('aria-label', d.name + ' ' + label + '，可换记录 / 签发 ' + fraction + '，抽取 P3 分叉')
    button.onclick = () => draw(anchors.get(d.name), 'fork3')
    box.append(title, value, strip, button)
    return box
  }

  function choose({ a, b, seed }) {
    for (const tab of tabs.children) tab.setAttribute('aria-pressed', String(tab.textContent === String(seed)))
    const scale = Math.max(a.prefixes, b.prefixes)
    const summary = node('div', 'et-delta')
    summary.append(node('strong', '', 'B 相对 A'))
    for (const [key, label] of [
      ['branching', '分叉前缀'],
      ['prefixes', '不同前缀'],
      ['fork3', '可换记录'],
      ['positions', '位置'],
    ]) summary.append(node('span', '', label + ' ' + delta(b[key] - a[key])))
    panel.replaceChildren(card(a, 'A 关闭', scale), card(b, 'B 开启', scale), summary)
  }

  for (const pair of pairs) {
    const tab = node('button', '', String(pair.seed))
    tab.type = 'button'
    tab.onclick = () => choose(pair)
    tabs.append(tab)
  }
  choose(pairs[0])
  section.append(node('div', 'et-caption', '签发后，固定 P1、P2 看 P3。每格代表一个不同前缀，着色表示存在分叉。'))
  table.after(section)
}
