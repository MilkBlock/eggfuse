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
    total: choices ** width,
  }
}
