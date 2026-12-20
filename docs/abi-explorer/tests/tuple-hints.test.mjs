import assert from 'node:assert/strict'
import test from 'node:test'
import { tupleHint } from '../web/tuple-hints.mjs'

const program = 'd1423790c896fd40f6df577f4d79710721fde6954afba60989512a3a58bf38b6'

function fixture() {
  function row(op, table, label, input, result, omitted = 0) {
    const links = [['结果', result]]
    if (input) links.push(['参数0', input])
    return { id: '(1,' + op + ',1)', table, label, links, omitted, goal: false }
  }
  const rows = [
    row(1, 217, 'TupleT', 'E1', 'E2'),
    row(2, 15, 'Arg', 'E2', 'E3'),
    row(3, 82, 'Get', 'E3', 'E4', 1),
    row(4, 218, 'TypeList-ith', 'E1', 'E5', 1),
    row(5, 186, 'StateT', null, 'E6'),
    row(6, 82, 'Get', 'E3', 'E8', 1),
    row(7, 82, 'Get', 'E9', 'E4', 1),
    row(8, 218, 'TypeList-ith', 'E1', 'E10', 1),
    row(9, 218, 'TypeList-ith', 'E11', 'E12', 1),
    // Same display names on other tables must not inflate the counts.
    row(10, 83, 'Get', 'E3', 'E4', 1),
    row(11, 219, 'TypeList-ith', 'E1', 'E13', 1),
  ]
  const goal = { id: 'Δ1', table: 57, label: 'ExprIsPure', links: [['参数0', 'E4']], goal: true }
  return {
    source: { program, kind: 'Primitive', rule: 105, refs: rows.slice(0, 5).map((r) => r.id) },
    frames: [{ rows }, { rows: [goal] }],
    groups: [{ tokens: [{ slot: 3, size: 999, options: [{ ref: rows[2].id }] }] }],
  }
}

test('P3 links through the selected Arg and the archived delta, P4 through the TupleT list', () => {
  const item = fixture()
  const before = structuredClone(item)
  for (const slot of [3, 4, 5]) {
    const hint = tupleHint(item, slot)
    assert.match(hint, /3 个 Get 地址中，2 个引用 P2 的结果，其中 1 个的输出匹配事后 Δ 的参数0/)
    assert.match(hint, /3 个 TypeList-ith 地址中，2 个与 P1 共用列表/)
    assert.match(hint, /i64 下标不可见.*公开地址.*完整菜单.*可行域/)
    assert.doesNotMatch(hint, /999/)
  }
  assert.deepEqual(item, before)
})

test('count distinct addresses even with repeated result aliases, without assuming uniqueness', () => {
  const item = fixture()
  item.frames[0].rows[5].links[0][1] = 'E4'
  item.frames[0].rows[7].links[0][1] = 'E5'
  assert.match(tupleHint(item, 3), /2 个的输出匹配事后 Δ/)
  assert.match(tupleHint(item, 4), /2 个与 P1 共用列表/)
})

test('only the R105 five-REF replay on the pinned program can show hints from slot three', () => {
  for (const slot of [undefined, null, 0, 1, 2, 3.5, '3', 6]) assert.equal(tupleHint(fixture(), slot), '')
  for (const bad of [null, {}, { source: {} }]) assert.equal(tupleHint(bad, 3), '')
  for (const patch of [{ program: 'other' }, { kind: 'Higher' }, { rule: '105' }, { rule: 106 }, { recipe: 1 }, { refs: [] }]) {
    const item = fixture()
    Object.assign(item.source, patch)
    assert.equal(tupleHint(item, 3), '')
  }
})

test('missing, conflicting or cross-frame evidence suppresses interpretation', () => {
  for (const change of [
    (rows, goals, refs) => refs.reverse(),
    (rows, goals, refs) => (refs[2] = '(1,3,2)'),
    (rows) => (rows[0].links[1][1] = 'E10'),
    (rows) => (rows[1].links[1][1] = 'E5'),
    (rows) => (rows[2].links[1][1] = 'E5'),
    (rows) => (rows[2].table = 83),
    (rows) => (rows[3].label = 'Get'),
    (rows) => (rows[4].goal = true),
    (rows) => rows.splice(4, 1),
    (rows) => rows.push({ ...rows[2] }),
    (rows) => rows[2].links.push(['结果', 'E4']),
    (rows) => rows[3].links.push(['参数1', 'E7']),
    (rows) => (rows[2].omitted = 0),
    (rows) => delete rows[3].omitted,
    (rows) => { rows[1].links = []; rows[2].links = [] },
    (_, goals) => goals.pop(),
    (_, goals) => (goals[0].links = []),
    (_, goals) => (goals[0].links[0][1] = 'E8'),
    (_, goals) => (goals[0].goal = false),
    (_, goals) => (goals[0].table = 56),
    (_, goals) => (goals[0].label = 'Other'),
  ]) {
    const item = fixture()
    change(item.frames[0].rows, item.frames[1].rows, item.source.refs)
    assert.equal(tupleHint(item, 3), '', change.toString())
  }
})
