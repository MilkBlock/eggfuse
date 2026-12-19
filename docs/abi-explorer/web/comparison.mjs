// Compare the chosen addresses only. E-class numbers and goal aliases are local to each record.
export function branchChange(previous, current, slot) {
  if (!previous || !current || !Number.isSafeInteger(slot) || slot < 1) return null
  const a = previous.source,
    b = current.source
  if (!['program', 'group', 'kind', 'rule'].every((k) => a[k] != null && a[k] === b[k])) return null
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
  return (change) => {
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
    put('caution', later ? '后续父槽也可能变化。' : '')
    back.setAttribute('aria-label', '切回上一条记录的 P' + slot + ' ' + from)
  }
}
