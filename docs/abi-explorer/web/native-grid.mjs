// Called only after the complete two-by-two witness has passed validation.
// Success here is terminal credit, irrespective of which final state it reached.
function positiveSupport(cells, slots, width) {
  const [x, y] = slots
  const positives = [...cells.values()].filter((cell) => cell.accepted && cell.credit > 0)
  const marginals = Array.from({ length: width }, (_, i) => new Set(positives.map((cell) => cell.ids[i])).size)
  const product = marginals.reduce((n, size) => n * size, 1)
  const byRow = new Map()
  for (const { ids } of positives) {
    if (!byRow.has(ids[x])) byRow.set(ids[x], [])
    byRow.get(ids[x]).push(ids[y])
  }
  return { successes: positives.length, marginals, product, j: 1 - positives.length / product, byRow }
}

// The clicked cell updates provenance only. The bank's replay always remains authoritative.
export function nativeGrid(panel, signedRefs) {
  const { choices, outcomes, sha256, varying, fixedFinal, bothSigned } = panel ?? {}
  const digest = (s) => typeof s === 'string' && /^[0-9a-f]{64}$/.test(s)
  if (!Array.isArray(signedRefs)) return null
  const width = signedRefs.length
  const varies = (x, y) => Array.isArray(varying) && varying.length === 2 && varying[0] === x && varying[1] === y
  const tuple = width === 5 && bothSigned === undefined && fixedFinal === false && varies(3, 4)
  const original = width === 2 && bothSigned === undefined && fixedFinal === undefined && varying === undefined
  const siblings = width === 2 && bothSigned === true && typeof fixedFinal === 'boolean' && varies(1, 2)
  const vector = (v) => Array.isArray(v) && v.length === width
  if (
    (!tuple && !original && !siblings) ||
    !digest(sha256) ||
    !Number.isSafeInteger(choices) ||
    choices < 2 ||
    !Number.isSafeInteger(choices ** width) ||
    !Array.isArray(outcomes) ||
    outcomes.length !== 4 ||
    (siblings && outcomes[1]?.accepted !== true)
  )
    return null
  const slots = tuple ? [2, 3] : [0, 1]
  const [x, y] = slots
  const signed = outcomes[0]
  const cells = new Map(),
    axes = [new Set(), new Set()]
  const addresses = new Map()
  for (const cell of outcomes) {
    if (
      !vector(cell?.ids) ||
      !vector(cell.refs) ||
      typeof cell.accepted !== 'boolean' ||
      !Number.isFinite(cell.credit) ||
      !digest(cell.final)
    )
      return null
    for (let i = 0; i < width; i++) {
      const id = cell.ids[i],
        ref = cell.refs[i]
      if (!Number.isSafeInteger(id) || id < 0 || id >= choices || typeof ref !== 'string' || !ref) return null
      if (addresses.has(id) && addresses.get(id) !== ref) return null
      if (!slots.includes(i) && id !== signed.ids[i]) return null
      addresses.set(id, ref)
    }
    axes[0].add(cell.ids[x])
    axes[1].add(cell.ids[y])
    cells.set(cell.ids[x] + ',' + cell.ids[y], cell)
    const swapped = (cell.ids[x] === signed.ids[x]) !== (cell.ids[y] === signed.ids[y])
    if (swapped && (cell.accepted || cell.credit !== 0)) return null
    if (!swapped && (!cell.accepted || cell.credit <= 0)) return null
    if (!swapped && cell !== signed && (cell.final === signed.final) !== (original || fixedFinal)) return null
  }
  if (
    signed.refs.some((ref, i) => ref !== signedRefs[i]) ||
    cells.size !== 4 ||
    axes.some((a) => a.size !== 2) ||
    new Set(addresses.values()).size !== addresses.size
  )
    return null
  const [rows, columns] = axes.map((a) => [...a].sort((a, b) => a - b))
  return {
    signed,
    rows,
    columns,
    slots,
    width,
    cells: rows.map((r) => columns.map((c) => cells.get(r + ',' + c))),
    tested: cells.size,
    support: positiveSupport(cells, slots, width),
    total: choices ** width,
  }
}

// Enhance the documented eight-cell R518 exchange. An incomplete or changed
// table stays readable as Markdown, with no inferred missing outcomes.
export function cubeFromRows(rows) {
  if (rows.length !== 5 || rows.some((r) => r.length !== 4)) return null
  const [header, ...body] = rows
  if (header[0] !== 'R518 · P1' || header[1] !== 'P2') return null
  const zs = header.slice(2).map((label) => /^P3 · (\d+)$/.exec(label)?.[1])
  if (zs.includes(undefined)) return null
  const cells = new Map()
  for (const [x, y, ...labels] of body) {
    for (const [i, label] of labels.entries()) {
      const ids = [x, y, zs[i]]
      if (ids.some((v) => !/^(0|[1-9]\d*)$/.test(v) || Number(v) >= 366)) return null
      if (cells.has(ids.join()) || !['+3', '拒绝'].includes(label)) return null
      cells.set(ids.join(), { ids, accepted: label === '+3', credit: label === '+3' ? 3 : 0 })
    }
  }
  const axes = [0, 1, 2].map((i) => [...new Set([...cells.values()].map((c) => c.ids[i]))])
  if (cells.size !== 8 || axes.some((a) => a.length !== 2)) return null
  const support = positiveSupport(cells, [0, 1], 3)
  if (support.successes !== 2 || support.product !== 8) return null
  return { cells, axes, support }
}

export function mountCube(table) {
  const cube = cubeFromRows([...table.rows].map((r) => [...r.cells].map((c) => c.textContent.trim())))
  if (!cube) return
  const { cells, axes: [xs, ys, zs], support } = cube
  function el(tag, cls, text = '') {
    const node = document.createElement(tag)
    node.className = cls
    node.textContent = text
    return node
  }
  const host = el('section', 'egg-quality egg-cube')
  host.setAttribute('aria-label', 'R518 三槽交叉核验')
  const head = el('div', 'eq-head')
  const tabs = el('div', 'eq-tabs')
  const grid = el('div', 'eq-cells')
  const line = el('div', 'eq-legend')
  line.setAttribute('aria-live', 'polite')
  head.append(el('strong', 'eq-title', '固定第一槽'), tabs, el('strong', '', '受检子域 J = ' + support.j.toFixed(2)))
  host.append(head, grid, line)
  for (const x of xs) {
    const tab = el('button', '', 'P1 · ' + x)
    tab.type = 'button'
    tab.onclick = () => {
      for (const b of tabs.children) b.setAttribute('aria-pressed', String(b === tab))
      grid.replaceChildren(el('span', '', 'P2 ↓　P3 →'), ...zs.map((z) => el('strong', '', z)))
      for (const y of ys) {
        grid.append(el('strong', '', y))
        for (const z of zs) {
          const ok = cells.get([x, y, z].join()).accepted
          grid.append(el('span', ok ? 'eq-ok' : 'eq-no', ok ? '成功 +3' : '× 拒绝'))
        }
      }
      const yes = [...cells.values()].find((c) => c.accepted && c.ids[0] === x)
      line.textContent = 'P1 选 ' + x + '，只有 P2 选 ' + yes.ids[1] + ' 且 P3 选 ' + yes.ids[2] +
        ' 时末步有贡献。切换 P1，观察成功格的位置。'
    }
    tabs.append(tab)
  }
  tabs.firstElementChild.click()
  const all = el('details', 'eq-evidence')
  all.append(el('summary', '', '全部 8 个组合与原始菜单下标'))
  table.before(host)
  host.append(all)
  all.append(table)
}
