// These table identities and the two hidden i64 columns belong to this program only.
const program = 'd1423790c896fd40f6df577f4d79710721fde6954afba60989512a3a58bf38b6'
const slots = [
  [217, 'TupleT'],
  [15, 'Arg'],
  [82, 'Get'],
  [218, 'TypeList-ith'],
  [186, 'StateT'],
]

function matches(row, [table, label]) {
  return row?.table === table && row.label === label
}

function alias(row, key) {
  if (!Array.isArray(row?.links)) return null
  const links = row.links.filter((link) => Array.isArray(link) && link[0] === key)
  if (links.length !== 1 || links[0].length !== 2) return null
  const value = links[0][1]
  return typeof value === 'string' && /^E\d+$/.test(value) ? value : null
}

// Read-only, retrospective explanation. Neither token menu sizes nor observed forks
// say how many of these public addresses are legal choices for the current slot.
export function tupleHint(item, slot) {
  if (![3, 4, 5].includes(slot)) return ''
  const source = item?.source
  const rows = item?.frames?.[0]?.rows
  const delta = item?.frames?.[1]?.rows
  if (
    source?.program !== program || source.kind !== 'Primitive' || source.rule !== 105 ||
    (source.recipe !== undefined && source.recipe !== source.rule) ||
    !Array.isArray(source.refs) || source.refs.length !== slots.length ||
    !Array.isArray(rows) || !Array.isArray(delta) || delta.length !== 1 ||
    !matches(delta[0], [57, 'ExprIsPure']) || delta[0].goal !== true
  ) return ''

  const visible = new Map()
  for (const row of rows) {
    if (row?.goal !== false || typeof row.id !== 'string' || !row.id || visible.has(row.id)) return ''
    visible.set(row.id, row)
  }
  const selected = source.refs.map((ref) => visible.get(ref))
  if (!slots.every((role, i) => matches(selected[i], role))) return ''

  const [tuple, arg, get, ith] = selected
  const list = alias(tuple, '参数0')
  const type = alias(tuple, '结果')
  const expr = alias(arg, '结果')
  const target = alias(delta[0], '参数0')
  if (!list || !type || !expr || !target || alias(arg, '参数0') !== type) return ''

  const gets = rows.filter((row) => matches(row, slots[2]))
  const linked = gets.filter((row) => alias(row, '参数0') === expr)
  const located = linked.filter((row) => alias(row, '结果') === target)
  const accesses = rows.filter((row) => matches(row, slots[3]))
  const shared = accesses.filter((row) => alias(row, '参数0') === list)
  if (!located.includes(get) || !shared.includes(ith)) return ''
  if ([get, ith].some((row) => row.omitted !== 1 || alias(row, '参数1'))) return ''

  return (
    'P3　同框 ' + gets.length + ' 个 Get 地址中，' + linked.length + ' 个引用 P2 的结果，' +
    '其中 ' + located.length + ' 个的输出匹配事后 Δ 的参数0。' +
    'P4　' + accesses.length + ' 个 TypeList-ith 地址中，' + shared.length + ' 个与 P1 共用列表。' +
    'i64 下标不可见。仅计公开地址，不代表完整菜单或可行域。'
  )
}
