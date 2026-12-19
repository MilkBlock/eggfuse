// One observation is a branching last-slot prefix, never an individual training row.
const stages = [
  ['candidates', '候选'],
  ['selected', '抽中'],
  ['productive', '有贡献'],
  ['issued', '签发'],
]
const labels = new Map([
  ['not_selected', '未选中'],
  ['repeat_ancestry', '祖先重复'],
  ['repeat_cell', '独立 Cell 重复'],
  ['no gain', '无增益'],
  ['no published Apply outputs', '无已发布的 Apply 输出'],
  ['external REF absent from prefix', '前缀缺少外部 REF'],
  ['unproductive step', '存在无贡献步骤'],
  ['duplicate', '重复调用'],
])
const labelFor = (key) => labels.get(key) ?? key
const count = (n) => Number.isSafeInteger(n) && n >= 0
const reason = (s) => typeof s === 'string' && s.trim().length > 0

function explain(gap, lost) {
  const counts = gap?.by_reason
  if (
    gap?.lost !== lost ||
    !counts ||
    typeof counts !== 'object' ||
    Array.isArray(counts) ||
    !Array.isArray(gap.multiple)
  ) {
    return null
  }

  const details = []
  let total = 0
  for (const [key, groups] of Object.entries(counts)) {
    if (!reason(key) || !count(groups) || groups === 0) return null
    total += groups
    if (key !== 'multiple') details.push({ groups, label: labelFor(key), raw: key })
  }
  // Split the "multiple" bucket by combination. A group is counted once even
  // if several different failures eliminated branches of the same prefix.
  let mixed = 0
  for (const entry of gap.multiple) {
    const { groups, reasons } = entry ?? {}
    if (!count(groups) || !groups || !Array.isArray(reasons) || !reasons.every(reason)) return null
    const keys = [...new Set(reasons)]
    if (keys.length < 2) return null
    mixed += groups
    details.push({
      groups,
      label: '多种原因（' + keys.map(labelFor).join('、') + '）',
      raw: keys.join(' + '),
    })
  }
  return total === lost && mixed === (counts.multiple ?? 0) ? details : null
}

export function retentionSeries(retention) {
  if (retention?.version !== 'ds_slot_retention_v1') return null
  const losses = retention.losses
  const base = losses?.branching?.candidates
  if (!count(base)) return null
  const result = []
  for (const [key, label] of stages) {
    const groups = losses.branching[key]
    if (!count(groups)) return null
    const before = result.at(-1)
    const lost = (before?.groups ?? base) - groups
    if (lost < 0) return null
    const reasons = before ? explain(losses[before.key + '_to_' + key], lost) : []
    if (!reasons) return null
    result.push({ key, label, groups, lost, reasons })
  }
  return result
}

// A third-slot fork need not be a last-slot fork. Loss reasons belong only to the latter.
export function thirdSeries(retention) {
  if (retention?.version !== 'ds_slot_retention_v1') return null
  const result = []
  for (const [key, label] of stages) {
    const groups = retention.stages?.[key]?.third?.branching
    if (!count(groups)) return null
    const lost = (result.at(-1)?.groups ?? groups) - groups
    if (lost < 0) return null
    result.push({ key, label, groups, lost, reasons: [] })
  }
  return result
}

export function mountRetention(element, retention) {
  const terminal = retentionSeries(retention)
  const third = terminal?.[0].groups === 0 && retention?.stages?.candidates?.third?.branching > 0
  const series = third ? thirdSeries(retention) : terminal
  element.replaceChildren()
  element.hidden = !series
  if (!series) return
  element.classList.add('paper', 'retention-panel')
  const el = (tag, text = '') => {
    const node = element.ownerDocument.createElement(tag)
    node.textContent = text
    return node
  }
  const fmt = (n) => n.toLocaleString('en-US')
  const base = series[0].groups
  const bar = (tag, n) => {
    const part = el(tag)
    part.style.width = (base ? (100 * n) / base : 0) + '%'
    return part
  }
  const head = el('header')
  head.append(
    el('h3', third ? '第三槽分叉保留' : '末槽分叉保留'),
    el(
      'span',
      third
        ? '固定前两槽，按第三槽出现不同地址的前缀组计。末槽分叉另计，本批为 0 组。'
        : '本分片 · 仅计末槽为 P2 或更后的分叉前缀组。样本量与目标切换另计。',
    ),
  )
  if (base > series.at(-1).groups) head.append(el('span', '绿色为保留，橙色为本步流失。'))
  const chart = el('ol')
  chart.setAttribute('aria-label', '各阶段保留的分叉组数，条长以候选为基准')
  element.append(head, chart)
  series.forEach(({ label, groups, lost, reasons }, i) => {
    const stage = el('li')
    const caption = el('div')
    caption.append(el('span', label), el('b', fmt(groups) + ' 组'))
    const track = el('span')
    track.className = 'retention-track'
    track.setAttribute('aria-hidden', 'true')
    track.append(bar('i', groups), bar('em', lost))
    stage.append(caption, track)
    chart.append(stage)
    if (!lost) return
    const note = el('p')
    note.append(el('strong', series[i - 1].label + ' → ' + label + '　' + fmt(lost) + ' 组失去分叉'))
    for (const reason of reasons) {
      const quantity = reasons.length > 1 ? ' ' + fmt(reason.groups) + ' 组' : ''
      const part = el('span', reason.label + quantity)
      part.title = reason.raw
      note.append(part)
    }
    element.append(note)
  })
  if (!base) element.append(el('p', '候选中未观察到此类分叉。'))
  else if (series.at(-1).groups === base) element.append(el('p', '全部候选分叉组均保留至签发。'))
}
