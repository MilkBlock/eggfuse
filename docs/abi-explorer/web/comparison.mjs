function sameRoot(a, b) {
  return ['program', 'group', 'kind', 'rule'].every((k) => a?.[k] != null && a[k] !== '' && a[k] === b?.[k])
}

export function branchChange(previous, current, slot) {
  if (!previous || !current || !Number.isSafeInteger(slot) || slot < 1) return null
  const a = previous.source,
    b = current.source
  if (!sameRoot(a, b)) return null
  if (!Array.isArray(a.refs) || !Array.isArray(b.refs)) return null
  const i = slot - 1
  if (i >= a.refs.length || i >= b.refs.length || a.refs[i] === b.refs[i]) return null
  if (!a.refs.slice(0, i).every((ref, k) => b.refs[k] === ref)) return null
  return {
    slot,
    from: a.refs[i],
    to: b.refs[i],
    previousId: previous.id,
    prefix: i,
    later: a.refs.length > slot || b.refs.length > slot,
  }
}

// Keep address changes separate from the reason a new terminal goal was produced.
export function followingSlots(a, b, slot) {
  const notes = []
  if (a.run != null && b.run != null && a.run !== b.run) notes.push('Run ' + a.run + ' → ' + b.run)
  const same = []
  for (let i = slot; i < Math.max(a.refs.length, b.refs.length); i++) {
    const label = 'P' + (i + 1)
    if (a.refs[i] === b.refs[i]) same.push(label)
    else notes.push(label + ' ' + (a.refs[i] ?? '无此槽') + ' → ' + (b.refs[i] ?? '无此槽'))
  }
  if (same.length) notes.push(same.join('、') + ' 保持不变')
  return notes.join('　·　')
}

function hasProjection(value) {
  if (typeof value !== 'string') return false
  try {
    const rows = JSON.parse(value)
    if (!Array.isArray(rows) || !rows.length) return false
    return rows.every((row) => {
      if (!Array.isArray(row) || row.length !== 2) return false
      const [table, fields] = row
      return Number.isSafeInteger(table) && fields !== null && typeof fields === 'object' && !Array.isArray(fields)
    })
  } catch {
    return false
  }
}

// Compare the server's canonical projection strings. Rendered E-numbers are local to a record.
function projectionNote(a, b) {
  if (
    !sameRoot(a, b) ||
    !Number.isSafeInteger(a.run) ||
    a.run !== b.run ||
    typeof a.frame !== 'string' ||
    !/^[0-9a-f]{64}$/.test(a.frame) ||
    a.frame !== b.frame ||
    !hasProjection(a.goalProjection) ||
    !hasProjection(b.goalProjection)
  )
    return ''
  const result = a.goalProjection === b.goalProjection ? '目标投影相同' : '目标投影有变化'
  return result + '。仅凭投影无法判断终图是否相同。'
}

export function mountComparison(root, revisit) {
  const panel = root.getElementById('comparison')
  const back = root.getElementById('revisit')
  const put = (name, text) => {
    root.getElementById(name).textContent = text
  }
  let active = null
  back.onclick = () => {
    if (active) revisit(active.previousId, active.slot)
  }
  return (change, previous, current) => {
    active = change
    panel.hidden = !active
    if (!active) return
    const { prefix, slot, from, to, later } = active
    const shared =
      prefix === 0 ? '相同起点与规则' : prefix === 1 ? 'P1 保持不变' : 'P1–P' + prefix + ' 保持不变'
    put('shared', shared)
    put('changed', 'P' + slot)
    put('from', from)
    put('to', to)
    const notes =
      previous && current
        ? [followingSlots(previous, current, slot), projectionNote(previous, current)]
        : [later ? '后续父槽未核对。' : '']
    put('caution', notes.filter(Boolean).join('　·　'))
    back.setAttribute('aria-label', '切回上一条记录的 P' + slot + ' ' + from)
  }
}
