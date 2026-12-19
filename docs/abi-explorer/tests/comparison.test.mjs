import assert from 'node:assert/strict'
import test from 'node:test'
import { branchChange, mountComparison } from '../web/comparison.mjs'

const from = {
  program: 'p',
  group: 'g',
  kind: 'Primitive',
  rule: 0,
  run: 0,
  frame: 'a'.repeat(64),
  refs: ['a', 'b', '(1,80,1)', '(6,1,5)', '(1,2,1)'],
  goalProjection: '[[2,{"1":7}],[5,{}]]',
}
const to = { ...from, refs: ['a', 'b', '(1,80,2)', '(7,1,5)', '(1,2,1)'] }
const suffix = 'P4 (6,1,5) → (7,1,5)　·　P5 保持不变'

function comparison() {
  const elements = {}
  const root = {
    getElementById(id) {
      return (elements[id] ??= { setAttribute(key, value) { this[key] = value } })
    },
  }
  const visits = []
  const show = mountComparison(root, (...args) => visits.push(args))
  function switchTo(a, b) {
    const change = branchChange({ id: 'a', source: a }, { id: 'b', source: b }, 3)
    show(change, a, b)
    return elements.comparison.hidden ? null : elements.caution.textContent
  }
  return { elements, switchTo, visits }
}

test('the projection note keeps the ordered prefix, changed address, later slots and back action', () => {
  const { elements, switchTo, visits } = comparison()
  assert.equal(switchTo(from, to), suffix + '　·　目标投影相同。仅凭投影无法判断终图是否相同。')
  assert.equal(elements.shared.textContent, 'P1–P2 保持不变')
  assert.equal(elements.changed.textContent, 'P3')
  assert.equal(elements.from.textContent, '(1,80,1)')
  assert.equal(elements.to.textContent, '(1,80,2)')
  elements.revisit.onclick()
  assert.deepEqual(visits, [['a', 3]])
})

test('changes in original row order, table, shared field, alias or multiplicity change the projection', () => {
  const { switchTo } = comparison()
  for (const goalProjection of [
    '[[5,{}],[2,{"1":7}]]',
    '[[3,{"1":7}],[5,{}]]',
    '[[2,{"2":7}],[5,{}]]',
    '[[2,{"1":8}],[5,{}]]',
    '[[2,{"1":7}],[5,{}],[5,{}]]',
  ]) {
    assert.equal(
      switchTo(from, { ...to, goalProjection }),
      suffix + '　·　目标投影有变化。仅凭投影无法判断终图是否相同。',
    )
  }
})

test('legacy or mismatched observations never inherit a previous projection verdict', () => {
  const { switchTo } = comparison()
  assert.match(switchTo(from, to), /目标投影相同/)
  assert.equal(switchTo(from, { ...to, run: 1 }), 'Run 0 → 1　·　' + suffix)
  assert.equal(switchTo(from, { ...to, frame: 'b'.repeat(64) }), suffix)
  for (const patch of [
    { run: undefined }, { frame: undefined }, { frame: 'a' },
    { goalProjection: undefined }, { goalProjection: null }, { goalProjection: '' },
    { goalProjection: [] }, { goalProjection: '[]' },
    { goalProjection: '[[2,{}' }, { goalProjection: '[[2,null]]' },
  ]) {
    assert.equal(switchTo({ ...from, ...patch }, to), suffix)
    assert.equal(switchTo(from, { ...to, ...patch }), suffix)
    assert.equal(switchTo({ ...from, ...patch }, { ...to, ...patch }), suffix)
  }
})

test('matching clocks and projections do not override a different root or earlier REF', () => {
  const { switchTo } = comparison()
  for (const patch of [
    { group: 'other' }, { program: 'other' }, { kind: 'Higher' }, { rule: 1 },
    { rule: undefined }, { refs: ['b', 'a', '(1,80,2)'] },
  ]) {
    assert.equal(switchTo(from, { ...to, ...patch }), null)
  }
  assert.equal(switchTo(from, from), null)
})
