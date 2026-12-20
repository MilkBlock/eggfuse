// Compare signed rows against the same frozen ancestry list, within one candidate pool.
const count = (n) => Number.isSafeInteger(n) && n >= 0
const pin = (s) => typeof s === 'string' && /^[0-9a-f]{64}$/.test(s)

function sameJSON(a, b) {
  if (a === b) return true
  if (!a || !b || typeof a !== 'object' || typeof b !== 'object' || Array.isArray(a) !== Array.isArray(b))
    return false
  const keys = Object.keys(a)
  return keys.length === Object.keys(b).length && keys.every((k) => Object.hasOwn(b, k) && sameJSON(a[k], b[k]))
}

function side(meta, name, enabled) {
  const issue = meta?.issuance
  if (issue?.request?.prefer_unseen !== enabled) return null
  const { request, issued, marginal, counts } = issue
  const prior = request.ranking_prior
  if (
    !pin(issue.program) || typeof issue.revision !== 'string' || !/^[0-9a-f]{40}$/.test(issue.revision) ||
    request.program !== 'sum-divisors' || request.prefix !== 'feeders' ||
    request.eligibility !== 'visible' || request.finish_pair !== true ||
    prior?.count !== 165 || ![prior.world, prior.native, prior.first_seen_order].every(pin) ||
    !pin(marginal?.paths) || !pin(marginal.cost_pin) ||
    ![request.seed, request.coverage_seed, request.draws, counts?.candidates, counts?.selected,
      issued, marginal.charged, marginal.outside_prior].every(count) ||
    request.draws > 64 || counts.selected !== Math.min(counts.candidates, request.draws) ||
    !issued || issued > counts.selected || marginal.charged < counts.selected ||
    marginal.outside_prior > issued || issue.draws?.all !== issued ||
    meta.count !== issued || meta.own?.all !== issued
  ) return null
  return { name, issued, outside_prior: marginal.outside_prior }
}

export function priorPair(index, number) {
  if (![1, 2, 3].includes(number)) return null
  const name = 'Fresh-U' + number
  const a = side(index?.[name + 'A'], name + 'A', false)
  const b = side(index?.[name + 'B'], name + 'B', true)
  if (!a || !b) return null
  const left = index[a.name].issuance
  const right = index[b.name].issuance
  const { candidates, selected } = left.counts
  const { charged, paths, cost_pin } = left.marginal
  if (
    left.program !== right.program || left.revision !== right.revision ||
    !sameJSON({ ...left.request, prefer_unseen: true }, right.request) ||
    candidates !== right.counts.candidates || selected !== right.counts.selected ||
    charged !== right.marginal.charged || paths !== right.marginal.paths || cost_pin !== right.marginal.cost_pin
  ) return null
  return { seed: left.request.coverage_seed, candidates, selected, charged, a, b }
}

function delta(n) {
  return n > 0 ? '+' + n : n < 0 ? '−' + -n : '持平'
}

export function mountPriorPairs(table, index, draw) {
  const anchors = new Map([...table.querySelectorAll('a.egg-draw')].map((a) => [a.dataset.eggDataset, a]))
  const pairs = [1, 2, 3]
    .map((number) => priorPair(index, number))
    .filter((p) => p && anchors.has(p.a.name) && anchors.has(p.b.name))
  if (!pairs.length) return

  function node(tag, css, text = '') {
    const el = table.ownerDocument.createElement(tag)
    el.className = css
    el.textContent = text
    return el
  }

  const section = node('section', 'egg-quality egg-third')
  section.setAttribute('aria-label', '优先选择未见祖先的配对对照')
  const head = node('div', 'eq-head')
  const tabs = node('div', 'eq-tabs')
  tabs.setAttribute('role', 'group')
  tabs.setAttribute('aria-label', '覆盖种子')
  head.append(node('strong', 'eq-title', '未见祖先优先'), node('span', 'et-caption', '覆盖种子'), tabs)
  const panel = node('div', 'et-panel')
  panel.setAttribute('aria-live', 'polite')
  section.append(head, panel)

  function card(d, label, scale) {
    const box = node('div', 'et-side')
    const title = node('div', 'et-title')
    title.append(node('strong', '', label), node('span', 'et-caption', d.name))
    const value = node('div', 'et-value')
    const percent = Number(((100 * d.outside_prior) / d.issued).toFixed(1))
    value.append(node('b', '', d.outside_prior + ' / ' + d.issued), node('span', 'et-caption', '新增 / 签发　' + percent + '%'))
    const strip = node('div', 'et-strip')
    strip.setAttribute('aria-hidden', 'true')
    strip.style.gridTemplateColumns = 'repeat(' + scale + ', minmax(0, 1fr))'
    for (let i = 0; i < d.issued; i++) strip.append(node('span', i < d.outside_prior ? 'et-fork' : ''))
    const button = node('button', 'et-draw', '随机回放 ↴')
    button.type = 'button'
    button.append(node('span', '', '全部签发 ' + d.issued + ' 条'))
    button.setAttribute('aria-label', d.name + '，从全部 ' + d.issued + ' 条签发记录中随机回放')
    button.onclick = () => draw(anchors.get(d.name), 'all')
    box.append(title, value, strip, button)
    return box
  }

  function choose(pair) {
    const { a, b, candidates, selected, charged } = pair
    for (const [i, p] of pairs.entries()) tabs.children[i].setAttribute('aria-pressed', String(p === pair))
    const scale = Math.max(a.issued, b.issued)
    const summary = node('div', 'et-delta')
    summary.append(
      node('strong', '', 'B 相对 A'),
      node('span', '', '新增 ' + delta(b.outside_prior - a.outside_prior)),
      node('span', '', '签发 ' + delta(b.issued - a.issued)),
      node('span', '', '同一批 ' + candidates + ' 条候选，各抽 ' + selected + ' 条，各计费 ' + charged + ' 个位置'),
    )
    panel.replaceChildren(card(a, 'A 对照', scale), card(b, 'B 优先未见祖先', scale), summary)
  }

  for (const pair of pairs) {
    const tab = node('button', '', String(pair.seed))
    tab.type = 'button'
    tab.onclick = () => choose(pair)
    tabs.append(tab)
  }
  choose(pairs[0])
  section.append(node('div', 'et-caption', '每格一条签发记录。着色表示祖先不在固定的 165 条中。只作组内比较，跨组可能重复。本次未训练模型。'))
  table.after(section)
}
