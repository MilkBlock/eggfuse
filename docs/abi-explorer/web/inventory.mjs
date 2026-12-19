// Only index scopes are comparable here. Never add overlapping snapshots.
export function retainedSeries(meta) {
  if (!meta) return null
  const { inventory, own, shapeOwn } = meta
  const { raw_issued: raw, unique_cells: cells, dual_unique: kept } = inventory.counts
  const { three, fork3 } = shapeOwn
  const { all, fork, late } = own
  const { studies } = inventory
  if (
    ![studies, raw, cells, kept, all, fork, late, three, fork3].every(
      (n) => Number.isSafeInteger(n) && n >= 0,
    ) ||
    studies < 1 ||
    kept < 1 ||
    raw < cells ||
    cells < kept ||
    kept !== all ||
    three > kept ||
    fork > kept ||
    late > fork ||
    fork3 > Math.min(three, late)
  )
    throw Error('去重索引分母不一致')
  return {
    studies,
    raw,
    cells,
    kept,
    segments: [
      ['具名调用重复', raw - cells],
      ['另有祖先重复', cells - kept],
      ['保留', kept],
    ],
    samples: [
      ['fork', '有分叉', fork, kept],
      ['late', '后槽分叉', late, kept],
      ['three', '至少三槽', three, kept],
      ['fork3', '第三槽分叉', fork3, three],
    ],
  }
}

function node(tag, css, text = '') {
  const n = document.createElement(tag)
  n.className = css
  n.textContent = text
  return n
}

export function mountInventory(table, index, draw) {
  const anchors = [...table.querySelectorAll('a.egg-draw')]
  const entries = anchors.map((a) => [a, retainedSeries(index[a.dataset.eggDataset])]).filter(([, d]) => d)
  if (!entries.length) return
  const section = node('section', 'egg-quality egg-inventory')
  section.setAttribute('aria-label', '去重与分叉对照')
  const head = node('div', 'eq-head')
  const tabs = node('div', 'eq-tabs')
  const panel = node('div', 'ei-result')
  panel.setAttribute('aria-live', 'polite')
  head.append(node('strong', 'eq-title', '从签发到可回放'), tabs)
  section.append(head, panel)
  function choose(anchor, data) {
    for (const btn of tabs.children)
      btn.setAttribute('aria-pressed', String(btn.dataset.name === anchor.dataset.eggDataset))
    const { raw, cells, kept, segments, samples } = data
    const stats = node('div', 'ei-stats')
    const ribbon = node('div', 'ei-ribbon')
    ribbon.setAttribute('aria-hidden', 'true')
    const legend = node('div', 'ei-legend')
    for (const [title, count] of [
      ['签发', raw],
      ['具名调用', cells],
      ['有序祖先', kept],
    ]) {
      const value = node('span', '', title)
      value.append(node('b', '', count.toLocaleString('en-US')))
      stats.append(value)
    }
    for (const [i, [label, count]] of segments.entries()) {
      const bar = node('span', 'ei-c' + i)
      bar.style.width = (100 * count) / raw + '%'
      ribbon.append(bar)
      const entry = node('span', '', label + ' ' + count)
      entry.prepend(node('i', 'ei-c' + i))
      legend.append(entry)
    }
    const actions = node('div', 'ei-actions')
    for (const [mode, label, count, total] of samples) {
      const b = node('button', '', label)
      b.type = 'button'
      b.disabled = !count
      const fraction = total ? count + ' / ' + total : '无分母'
      b.append(node('strong', '', fraction + (count ? ' ↴' : '')))
      b.setAttribute(
        'aria-label',
        anchor.dataset.eggDataset + ' ' + label + ' ' + fraction + (count ? ' 随机回放' : ''),
      )
      b.onclick = () => draw(anchor, mode)
      actions.append(b)
    }
    const foot = node(
      'div',
      'ei-note',
      anchor.dataset.eggDataset + '　第三槽分叉以至少三槽的记录为分母。各快照有重叠。',
    )
    panel.replaceChildren(stats, ribbon, legend, actions, foot)
  }
  const orders = new Map([
    ['Fresh-Append', '原序追加'],
    ['Fresh-PairFirst', '同终图优先'],
    ['Fresh-PairPlus', '再保留 P3'],
  ])
  for (const [a, d] of entries) {
    const tab = node('button', '', orders.get(a.dataset.eggDataset) ?? d.studies + ' 批')
    tab.type = 'button'
    tab.dataset.name = a.dataset.eggDataset
    tab.onclick = () => choose(a, d)
    tabs.append(tab)
  }
  choose(...entries[0])
  table.after(section)
}
