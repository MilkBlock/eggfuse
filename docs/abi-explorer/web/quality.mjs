// Keep release rows, inherited rows and merged pool views on separate denominators.
const metricNames = {
  late: '后槽分叉',
  fork: '任意槽分叉',
  three: '至少三槽',
  fork3: '第三槽分叉',
  source: '最大来源占比',
}
const format = new Intl.NumberFormat('en-US')
const percent = new Intl.NumberFormat('en-US', {
  style: 'percent',
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
})

export function series(catalog, index, mode, inherited) {
  if (catalog.version !== 1 || !Object.hasOwn(metricNames, mode)) throw Error('无法识别这版证据')
  return Object.entries(catalog.datasets).map(([dataset, d]) => {
    if (mode === 'source') return { dataset, count: d.largest.count, total: d.pool, label: d.largest.name }
    const combined = inherited && d.ancestors.length > 0
    const meta = index[dataset]
    const counts = combined ? meta?.combined : meta?.own
    if (!counts) return { dataset, missing: true }
    const members = combined ? [...d.ancestors, dataset] : [dataset]
    let total = 0
    for (const name of members) {
      const entry = catalog.datasets[name]
      if (
        !entry ||
        entry.sha256 !== index[name]?.sha256 ||
        entry.release.slice(0, 8) !== index[name]?.release ||
        entry.count !== index[name]?.count
      )
        throw Error('发布摘要或记录数不一致')
      total += entry.count
    }
    if (mode === 'three' || mode === 'fork3') {
      const shape = combined ? meta.shapeCombined : meta.shapeOwn
      if (!shape) return { dataset, missing: true }
      const { three, fork3 } = shape
      if (
        counts.all !== total ||
        !Number.isSafeInteger(three) ||
        !Number.isSafeInteger(fork3) ||
        fork3 < 0 ||
        three < fork3 ||
        three > total ||
        fork3 > counts.late
      )
        throw Error('三槽分母和分叉记录不一致')
      return {
        dataset,
        count: shape[mode],
        total: mode === 'three' ? total : three,
        combined,
        label: members.join(' + '),
      }
    }
    if (
      counts.all !== total ||
      !Number.isSafeInteger(counts[mode]) ||
      counts[mode] < 0 ||
      counts[mode] > total
    )
      throw Error('抽样范围和计数不一致')
    return { dataset, count: counts[mode], total, combined, label: members.join(' + ') }
  })
}

function el(tag, cls, text = '') {
  const e = document.createElement(tag)
  e.className = cls
  e.textContent = text
  return e
}

// An enhancement of a versioned table. The Markdown and sample links work independently.
export function mountQuality(table, catalog, index, draw) {
  const rows = new Map([...table.querySelectorAll('a.egg-draw')].map((a) => [a.dataset.eggDataset, a]))
  if (
    rows.size !== Object.keys(catalog.datasets).length ||
    Object.keys(catalog.datasets).some((k) => !rows.has(k))
  )
    return
  const host = el('section', 'egg-quality')
  host.setAttribute('aria-label', '数据质量对照')
  const head = el('div', 'eq-head')
  const tabs = el('div', 'eq-tabs')
  const title = el('strong', 'eq-title', '质量对照')
  const range = el('label', 'eq-inherit')
  const checkbox = el('input', '')
  checkbox.type = 'checkbox'
  range.append(checkbox, '含继承分片')
  const chart = el('div', 'eq-chart')
  const legend = el('div', 'eq-legend')
  legend.setAttribute('aria-live', 'polite')
  const evidence = el('details', 'eq-evidence')
  const expand = el('summary', '', '计数口径与签名')
  const details = el('div', '')
  evidence.append(expand, details)
  let mode = 'late'
  function render() {
    const pool = mode === 'source'
    range.hidden = pool
    for (const b of tabs.children) b.setAttribute('aria-pressed', String(b.dataset.metric === mode))
    const description = pool
      ? '最大来源的视图数 / 合并去重池视图数'
      : mode === 'fork3'
        ? '固定前两槽后，第三槽出现多个地址的记录数 / 至少三槽的记录数'
        : { late: '第二槽起至少一次分叉', fork: '任意槽至少一次分叉', three: '至少有三个父槽' }[mode] +
          '的记录数 / ' +
          (checkbox.checked ? '含继承的可读记录' : '本批可读记录')
    legend.textContent =
      description + (pool ? '　来源越集中，单一来源的占比越高。' : '　点条形抽取符合条件的样本。')
    let values
    try {
      values = series(catalog, index, mode, checkbox.checked)
    } catch (e) {
      chart.replaceChildren(el('span', 'eq-error', e.message + '，该对照暂不可用。'))
      details.replaceChildren()
      return
    }
    chart.replaceChildren(
      ...values.map((v) => {
        const clickable = !pool && v.count > 0
        const line = el(clickable ? 'button' : 'div', 'eq-row')
        const ratio = v.missing || !v.total ? null : v.count / v.total
        const meter = el('span', 'eq-track')
        const bar = el('span', 'eq-bar')
        const percentText = v.missing ? '缺测' : !v.total ? '无分母' : percent.format(ratio)
        if (ratio != null) bar.style.width = String(100 * ratio) + '%'
        meter.append(bar)
        const count = v.missing ? '分片不完整' : format.format(v.count) + ' / ' + format.format(v.total)
        const label = el('span', 'eq-name', v.dataset)
        if (pool) label.append(el('small', '', v.label))
        line.append(label, meter, el('span', 'eq-value', percentText), el('span', 'eq-count', count))
        if (clickable) {
          line.type = 'button'
          line.setAttribute(
            'aria-label',
            v.dataset + ' 抽取' + metricNames[mode] + '样本，' + count + '，' + percentText,
          )
          line.onclick = () => draw(rows.get(v.dataset), mode, v.combined)
        }
        return line
      }),
    )
    host.dataset.metric = mode
    const note = pool
      ? catalog.inventory.period + ' · ' + catalog.inventory.source + '。按历史合并池计，不代表训练曝光。'
      : catalog.exports.date +
        ' 本机核验导出 · ' +
        catalog.exports.source +
        '。固定起点、规则和有序父槽前缀，记录最多计一次。发布范围可能重叠，不能相加。仅统计观察到的下一地址，无法判定目标切换或 Native 合法集合。'
    details.replaceChildren(el('div', 'eq-note', note))
    for (const v of values) {
      const d = catalog.datasets[v.dataset]
      const item = el('details', 'eq-id')
      item.append(
        el(
          'summary',
          '',
          (pool ? v.dataset + ' 合并池' : v.label || v.dataset + ' 分片不完整') +
            '　·　' +
            d.release.slice(0, 8),
        ),
      )
      const digests = [
        ['发布', d.release],
        ['顺序', d.order],
        ['增量', d.increment],
        ['本批导出', d.sha256],
      ]
      for (const [name, digest] of digests) if (digest) item.append(el('code', '', name + '  ' + digest))
      details.append(item)
    }
  }
  for (const [key, label] of Object.entries(metricNames)) {
    const b = el('button', '', label)
    b.type = 'button'
    b.dataset.metric = key
    b.onclick = () => {
      mode = key
      render()
    }
    tabs.append(b)
  }
  checkbox.onchange = render
  head.append(title, tabs, range)
  host.append(head, legend, chart, evidence)
  render()
  table.after(host)
}
