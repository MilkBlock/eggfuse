import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'
import { branchChange, followingSlots } from '../web/comparison.mjs'
import { series } from '../web/quality.mjs'

const catalog = JSON.parse(readFileSync(new URL('../replay/catalog.json', import.meta.url), 'utf8'))
const index = Object.fromEntries(
  Object.entries(catalog.datasets).map(([key, entry]) => [
    key,
    {
      release: entry.release.slice(0, 8),
      sha256: entry.sha256,
      count: entry.count,
    },
  ]),
)
index.DS1.own = { all: 18593, fork: 17662, late: 4290 }
index['DS1-grid'].own = { all: 224, fork: 224, late: 224 }
index['DS1-grid'].combined = { all: 18817, fork: 17886, late: 4514 }
const grid = (mode, inherit) => series(catalog, index, mode, inherit).find((v) => v.dataset === 'DS1-grid')

test('switching scopes changes both counts, while source concentration always uses the merged pool', () => {
  assert.deepEqual(grid('late', false), {
    dataset: 'DS1-grid',
    count: 224,
    total: 224,
    label: 'DS1-grid',
    combined: false,
  })
  const combined = grid('late', true)
  assert.equal(combined.total, 18817)
  assert.equal(combined.count, 4514)
  assert.equal(grid('fork', true).count, 17886)
  assert.deepEqual(grid('source', true), grid('source', false))
  assert.equal(grid('source', true).total, 23294)
  assert.equal(grid('source', false).count, 9459)
  assert.equal(series(catalog, index, 'late', true)[0].combined, false)
})
test('missing scopes are never zeros and mismatched evidence fails closed', () => {
  assert.equal(series(catalog, index, 'late', true).find((r) => r.dataset === 'DS2-H').missing, true)
  for (const patch of [{ sha256: 'mismatch' }, { count: 1 }, { own: { all: 18593, late: 18594 } }]) {
    const bad = { ...index, DS1: { ...index.DS1, ...patch } }
    assert.throws(() => series(catalog, bad, 'late', false))
  }
  assert.equal(series(catalog, {}, 'source', true).length, 4)
})

test('comparison only accepts a different versioned address with an identical ordered prefix', () => {
  const a = {
    id: 'a',
    source: { program: 'program', group: 'group', kind: 'Higher', rule: 'layout', refs: ['x', 'x', 'z'] },
  }
  const b = { id: 'b', source: { ...a.source, refs: ['x', 'x', 'w'] } }
  assert.deepEqual(branchChange(a, b, 3), {
    slot: 3,
    from: 'z',
    to: 'w',
    previousId: 'a',
    prefix: 2,
    later: false,
  })
  assert.equal(branchChange(b, a, 3).previousId, 'b')
  for (const patch of [
    { group: 'other' },
    { rule: 'other' },
    { kind: 'Primitive' },
    { program: 'other' },
    { refs: ['x', 'y', 'w'] },
    { refs: ['x', 'x'] },
  ]) {
    assert.equal(branchChange(a, { ...b, source: { ...b.source, ...patch } }, 3), null)
  }
  for (const k of [0, null, 1, 2, 4, 3.1]) assert.equal(branchChange(a, b, k), null)
  assert.equal(branchChange(a, a, 3), null)
})

test('third-slot opportunities condition on rows with at least three slots', () => {
  const input = {
    ...index,
    'DS1-grid': {
      ...index['DS1-grid'],
      shapeOwn: { three: 160, fork3: 160 },
      shapeCombined: { three: 12337, fork3: 357 },
    },
  }
  const row = (mode, inherit, ix = input) =>
    series(catalog, ix, mode, inherit).find((r) => r.dataset === 'DS1-grid')
  assert.equal(row('three', false).total, 224)
  assert.equal(row('fork3', false).total, 160)
  assert.equal(row('fork3', true).total, 12337)
  assert.equal(row('fork3', true).count, 357)
  assert.equal(row('fork3', true, index).missing, true)
  for (const bad of [
    { three: 140, fork3: 163 },
    { three: 260, fork3: 100 },
    { three: 160, fork3: false },
  ]) {
    input['DS1-grid'].shapeOwn = bad
    assert.throws(() => row('fork3', false))
  }
  input['DS1-grid'].shapeOwn = { three: 0, fork3: 0 }
  assert.equal(row('fork3', false).total, 0)
})

test('following slots compare exact addresses and mark differing clocks independently', () => {
  const a = { run: 9, refs: ['a', 'b', '(1,80,1)', '(6,1,5)', '(1,2,1)'] }
  const b = { run: 9, refs: ['a', 'b', '(1,84,1)', '(7,1,5)', '(1,2,1)'] }
  assert.equal(followingSlots(a, b, 3), 'P4 (6,1,5) → (7,1,5)　·　P5 保持不变')
  assert.equal(followingSlots(b, a, 3), 'P4 (7,1,5) → (6,1,5)　·　P5 保持不变')
  assert.equal(followingSlots(a, b, 5), '')
  assert.equal(followingSlots(a, { ...b, run: 11 }, 5), 'Run 9 → 11')
  assert.equal(followingSlots(a, { ...b, refs: b.refs.slice(0, 4) }, 4), 'P5 (1,2,1) → 无此槽')
})
