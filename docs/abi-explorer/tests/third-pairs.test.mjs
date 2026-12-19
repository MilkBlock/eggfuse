import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'
import { mountThirdPairs, thirdPair } from '../web/third-pairs.mjs'

const issues = JSON.parse(readFileSync(new URL('../replay/issuances.json', import.meta.url), 'utf8'))
// Indexed by check.py over each signed replay. These are not the late draw counts.
const fork3 = { '1A': 4, '1B': 11, '2A': 4, '2B': 11, '3A': 5, '3B': 9 }
function fixture() {
  const index = {}
  for (const [suffix, rows] of Object.entries(fork3)) {
    const name = 'Fresh-Third' + suffix
    const issuance = structuredClone(issues[name])
    index[name] = { issuance, count: 14, own: { ...issuance.draws }, shapeOwn: { three: 14, fork3: rows } }
  }
  return index
}

test('the three matched requests compare prefix groups, signed rows and positions separately', () => {
  const index = fixture()
  const before = structuredClone(index)
  const data = [1, 2, 3].map((n) => {
    const { seed, a, b } = thirdPair(index, n)
    const values = (d) => [d.branching, d.prefixes, d.fork3, d.issued, d.positions]
    return [seed, values(a), values(b)]
  })
  assert.deepEqual(data, [
    [213631, [2, 12, 4, 14, 109], [5, 8, 11, 14, 109]],
    [224863, [2, 12, 4, 14, 106], [5, 8, 11, 14, 105]],
    [275015, [2, 11, 5, 14, 112], [4, 9, 9, 14, 111]],
  ])
  assert.deepEqual(index, before)
})

test('do not pair different requests or treat an unavailable shard or shape as a zero', () => {
  for (const change of [
    (m) => delete m.issuance,
    (m) => delete m.issuance.request.complete_third,
    (m) => (m.issuance.request.complete_third = false),
    (m) => m.issuance.request.coverage_seed++,
    (m) => m.issuance.request.seed++,
    (m) => m.issuance.request.rounds++,
    (m) => (m.issuance.request.new_option = true),
    (m) => (m.issuance.revision = 'other'),
    (m) => (m.issuance.program = 'other'),
    (m) => delete m.shapeOwn.fork3,
    (m) => (m.shapeOwn.three = 13),
    (m) => (m.issuance.positions = 12),
    (m) => (m.issuance.third.branching = false),
    (m) => (m.issuance.third.prefixes = 10),
    (m) => (m.issuance.draws.all = 17),
    (m) => (m.shapeOwn.fork3 = 9),
    (m) => (m.own.all = 13),
  ]) {
    const index = fixture()
    change(index['Fresh-Third1B'])
    assert.equal(thirdPair(index, 1), null)
    assert.ok(thirdPair(index, 2))
  }
  assert.equal(thirdPair({}, 3), null)
})

test('a post-P3 fork is not evidence for a third-slot alternative', () => {
  const index = fixture()
  index['Fresh-Third1B'].shapeOwn.fork3 = 10
  assert.equal(index['Fresh-Third1B'].issuance.draws.late, 11)
  assert.equal(thirdPair(index, 1).b.fork3, 10)
})

function tableFixture(index) {
  const anchors = Object.keys(index).reverse().map((eggDataset) => ({ dataset: { eggDataset } }))
  function createElement(tag) {
    return {
      tag, children: [], style: {}, attrs: {},
      append(...nodes) { this.children.push(...nodes) },
      replaceChildren(...nodes) { this.children = nodes },
      setAttribute(key, value) { this.attrs[key] = value },
    }
  }
  return {
    anchors, ownerDocument: { createElement },
    querySelectorAll(query) {
      assert.equal(query, 'a.egg-draw')
      return anchors
    },
    after(node) { this.section = node },
  }
}

test('the selected seed keeps both keyboard actions bound to their own table rows', () => {
  const index = fixture()
  const table = tableFixture(index)
  const draws = []
  mountThirdPairs(table, index, (...args) => draws.push(args))
  const [head, panel] = table.section.children
  const tabs = head.children.at(-1).children
  assert.deepEqual(tabs.map((t) => t.textContent), ['213631', '224863', '275015'])
  assert.equal(panel.attrs['aria-live'], 'polite')
  for (const [i, tab] of tabs.entries()) {
    assert.equal(tab.tag, 'button')
    tab.onclick()
    assert.equal(tab.attrs['aria-pressed'], 'true')
    assert.equal(tabs.filter((t) => t.attrs['aria-pressed'] === 'true').length, 1)
    const [left, right, summary] = panel.children
    assert.equal(summary.children.at(-1).textContent, i === 0 ? '位置 持平' : '位置 −1')
    for (const [side, card] of [['A', left], ['B', right]]) {
      const button = card.children.at(-1)
      const name = 'Fresh-Third' + (i + 1) + side
      assert.equal(button.tag, 'button')
      assert.equal(button.disabled, false)
      assert.ok(button.attrs['aria-label'].includes(name))
      button.onclick()
      const [anchor, mode] = draws.at(-1)
      assert.equal(anchor, table.anchors.find((a) => a.dataset.eggDataset === name))
      assert.equal(mode, 'fork3')
    }
  }
  assert.equal(draws.length, 6)
})

test('only intact pairs with both replay links are mounted', () => {
  const index = fixture()
  const table = tableFixture(index)
  mountThirdPairs(table, {}, null)
  assert.equal(table.section, undefined)
  delete index['Fresh-Third1A']
  table.anchors.shift()
  mountThirdPairs(table, index, null)
  const tabs = table.section.children[0].children.at(-1).children
  assert.deepEqual(tabs.map((t) => t.textContent), ['224863'])
})
