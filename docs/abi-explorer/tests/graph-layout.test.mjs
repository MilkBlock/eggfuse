// Synthetic cases for layout invariants only. No private records or WASM required.
import assert from 'node:assert/strict'
import test from 'node:test'
import { layout } from '../web/graph-layout.mjs'
import { graphViewport } from '../web/graph-panel.js'

const port = (id, eq, fields = [], goal = false) => ({
  id,
  label: 'Add',
  sort: 'Math',
  goal,
  links: [...fields.map((c, i) => ['参数' + i, c]), ...(eq ? [['结果', eq]] : [])],
})
const defaults = { mode: 'focus', bound: [], current: [], other: [], pin: '', binding: true, recipe: 4 }
const shownIds = (result) => new Set([...result.dot.matchAll(/id="port-(\d+)"/g)].map((m) => Number(m[1])))

test('keep exact addresses and slot occurrences, even when one port is reused', () => {
  const id = '(2305843009213693952,2,4)'
  const rows = [port(id, 'E1'), port('x', 'E2', ['E1'])]
  const { dot, shown } = layout({ ...defaults, rows, current: ['x'], bound: [id, id] })
  assert.equal(shown, 2)
  assert.ok(dot.includes(id))
  assert.match(dot, /binding -> n0 .* P1 /)
  assert.match(dot, /binding -> n0 .* P2 /)
  assert.match(dot, /binding -> n1 .* P3 /)
  assert.match(dot, /n1 -> n0 .*lhead=cluster_0/)
})

test('focus, near and all preserve current, prior slots, pinned port and connected targets', () => {
  const rows = Array.from({ length: 50 }, (_, i) => port(String(i), 'E' + i))
  const targets = Array.from({ length: 24 }, (_, i) => port('Δ' + i, 'E' + (50 + i), ['E' + i], true))
  const params = {
    ...defaults,
    rows: [...rows, ...targets],
    current: ['23'],
    bound: rows.slice(0, 10).map((r) => r.id),
    other: rows.slice(24, 49).map((r) => r.id),
    pin: '49',
  }
  const [focus, near, all] = ['focus', 'near', 'all'].map((mode) => layout({ ...params, mode }))
  const ids = shownIds(focus)
  for (const i of [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 23, 49, 73]) assert.ok(ids.has(i))
  for (const i of ids) assert.ok(shownIds(near).has(i))
  assert.equal(focus.otherShown, 3)
  assert.equal(near.otherShown, 10)
  assert.equal(all.otherShown, 25)
  assert.equal(focus.goalShown, 6)
  assert.equal(near.goalShown, 24)
  assert.equal(all.shown, 74)
  assert.deepEqual(layout({ ...params, pin: 'Δ20' }).goalShown, 6)
  assert.ok(shownIds(layout({ ...params, pin: 'Δ20' })).has(70))
})

test('unpublished results stay separate and graph labels cannot inject DOT syntax', () => {
  const rows = [port('a', null), port('b', null), port('c', 'E0'), port('d', 'E0', ['E9'])]
  rows[0].label = 'op"\n-> fake'
  const { dot, classes } = layout({ ...defaults, rows, mode: 'all' })
  assert.equal(classes, 1)
  assert.equal((dot.match(/subgraph cluster_/g) || []).length, 3)
  assert.match(dot, /stub0 .*label="E9"/)
  assert.ok(dot.includes('op\\" -> fake'))
})

test('landscape focus lays out a chain left to right without changing ports or edges', () => {
  const rows = Array.from({ length: 8 }, (_, i) => port(String(i), 'E' + i, i ? ['E' + (i - 1)] : []))
  const params = { ...defaults, rows, current: ['7'], bound: ['6'] }
  const portrait = layout(params)
  const wide = layout({ ...params, landscape: true })
  assert.match(wide.dot, /rankdir=LR/)
  assert.equal(wide.dot.replace(/^graph \[rankdir=LR.*\n/m, ''), portrait.dot)
  for (const mode of ['near', 'all']) {
    assert.deepEqual(layout({ ...params, mode, landscape: true }), layout({ ...params, mode }))
  }
  const fan = layout({ ...params, landscape: true, other: ['2', '3', '4'] })
  assert.doesNotMatch(fan.dot, /rankdir=LR/)
})

function assertVisible(view, box, width, height) {
  const { x, y, scale } = view
  const epsilon = 1e-7
  assert.ok(x + box.x * scale >= 14 - epsilon)
  assert.ok(y + box.y * scale >= 11 - epsilon)
  assert.ok(x + (box.x + box.width) * scale <= width - 14 + epsilon)
  assert.ok(y + (box.y + box.height) * scale <= height - 46 - 11 + epsilon)
}

test('focus keeps a readable neighbourhood above the controls, fit restores the full extent', () => {
  const image = { x: 0, y: 0, width: 475, height: 970 }
  const current = { x: 250, y: 702, width: 128, height: 48 }
  const bound = { x: 70, y: 618, width: 320, height: 150 }
  const wide = graphViewport(700, 265, image, [current, bound, image])
  assert.equal(wide.scale, 1)
  assertVisible(wide, bound, 700, 265)
  const full = graphViewport(700, 265, image)
  assert.equal(full.scale, 197 / 970)
  assertVisible(full, image, 700, 265)
})

test('focus protects both the pinned and current ports near any edge, even in a narrow panel', () => {
  const image = { width: 1200, height: 900 }
  for (const x of [0, 376, 760]) {
    for (const y of [0, 342, 730]) {
      const primary = { x, y, width: 440, height: 170 }
      const view = graphViewport(310, 215, image, [primary])
      assertVisible(view, primary, 310, 215)
      assert.ok(view.scale > 0.6)
    }
  }
  const readable = { width: 430, height: 160 }
  const spot = { x: 0, y: 0, width: 90, height: 44 }
  assert.deepEqual(graphViewport(700, 265, readable, [spot]), graphViewport(700, 265, readable))
})
