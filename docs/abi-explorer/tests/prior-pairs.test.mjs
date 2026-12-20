import assert from 'node:assert/strict'
import test from 'node:test'
import { mountPriorPairs, priorPair } from '../web/prior-pairs.mjs'

const hash = (digit) => digit.repeat(64)

function fixture() {
  const index = {}
  for (const number of [1, 2, 3]) {
    for (const arm of ['A', 'B']) {
      const enabled = arm === 'B'
      const issued = enabled ? 7 : 8
      const outside_prior = enabled ? number - 1 : 1
      const prior = { world: hash('a'), native: hash('b'), first_seen_order: hash('c'), count: 165 }
      const request = {
        program: 'sum-divisors', prefix: 'feeders', eligibility: 'visible', finish_pair: true,
        seed: 100, rounds: 2, trials: 120, draws: 10, coverage_seed: 400 + number, prefer_unseen: enabled,
        ranking_prior: enabled ? Object.fromEntries(Object.entries(prior).reverse()) : prior,
      }
      const issuance = {
        revision: 'e'.repeat(40), program: hash('a'), issued, request, draws: { all: issued },
        counts: { candidates: 9, selected: 9 },
        marginal: { outside_prior, charged: 90, paths: hash(String(number)), cost_pin: hash('f') },
      }
      index['Fresh-U' + number + arm] = { issuance, count: issued, own: { all: issued } }
    }
  }
  return index
}

test('match by controls and pins, keep the signed denominator distinct from actual and planned draws', () => {
  const index = fixture()
  const before = structuredClone(index)
  for (const n of [1, 2, 3]) {
    assert.deepEqual(priorPair(index, n), {
      seed: 400 + n, candidates: 9, selected: 9, charged: 90,
      a: { name: 'Fresh-U' + n + 'A', issued: 8, outside_prior: 1 },
      b: { name: 'Fresh-U' + n + 'B', issued: 7, outside_prior: n - 1 },
    })
  }
  assert.deepEqual(index, before)
  for (const n of [0, '1', 4, 1.5]) assert.equal(priorPair(index, n), null)
})

test('mismatched request, pool, version, cost or prior suppresses only that pair', () => {
  for (const change of [
    (x) => (x.request.prefer_unseen = false),
    (x) => x.request.coverage_seed++,
    (x) => x.request.rounds++,
    (x) => (x.request.extra = true),
    (x) => (x.request.ranking_prior.native = hash('8')),
    (x) => (x.request.ranking_prior.first_seen_order = hash('7')),
    (x) => (x.program = hash('b')),
    (x) => (x.revision = 'b'.repeat(40)),
    (x) => x.marginal.charged++,
    (x) => (x.marginal.paths = hash('8')),
    (x) => (x.marginal.cost_pin = hash('9')),
    (x) => { x.counts.candidates++; x.counts.selected++ },
  ]) {
    const index = fixture()
    change(index['Fresh-U1B'].issuance)
    assert.equal(priorPair(index, 1), null)
    assert.ok(priorPair(index, 2))
  }
})

test('matching invalid values are not evidence, and missing observations are not zeros', () => {
  for (const change of [
    (x) => delete x.request.ranking_prior,
    (x) => (x.request.ranking_prior.count = 164),
    (x) => (x.request.ranking_prior.world = hash('A')),
    (x) => (x.request.program = 'mini'),
    (x) => (x.request.prefix = 'tuples'),
    (x) => (x.request.eligibility = 'distinct'),
    (x) => (x.request.finish_pair = 1),
    (x) => (x.marginal.charged = 0),
    (x) => (x.marginal.charged = 1.5),
    (x) => (x.marginal.cost_pin = 'short'),
    (x) => (x.marginal.paths = hash('G')),
    (x) => (x.marginal.outside_prior = x.issued + 1),
    (x) => (x.marginal.outside_prior = false),
    (x) => delete x.marginal.outside_prior,
    (x) => delete x.marginal,
    (x) => x.counts.selected--,
    (x) => (x.draws.all = 10),
    (x) => (x.issued = 0),
  ]) {
    const index = fixture()
    for (const arm of ['A', 'B']) change(index['Fresh-U1' + arm].issuance)
    assert.equal(priorPair(index, 1), null)
  }
  const index = fixture()
  index['Fresh-U1B'].own.all++
  index['Fresh-U2A'].count--
  delete index['Fresh-U3A']
  for (const n of [1, 2, 3]) assert.equal(priorPair(index, n), null)
})

function tableFor(index) {
  const anchors = Object.keys(index).reverse().map((eggDataset) => ({ dataset: { eggDataset } }))
  function createElement(tag) {
    return {
      tag, attrs: {}, children: [], style: {},
      append(...children) { this.children.push(...children) },
      replaceChildren(...children) { this.children = children },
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

test('tabs compare outside-prior counts while all six buttons draw from their full signed shard', () => {
  const index = fixture()
  const table = tableFor(index)
  const draws = []
  mountPriorPairs(table, index, (...args) => draws.push(args))
  const [head, panel, caption] = table.section.children
  const tabs = head.children.at(-1).children
  assert.deepEqual(tabs.map((tab) => tab.textContent), ['401', '402', '403'])
  assert.equal(panel.attrs['aria-live'], 'polite')
  assert.match(caption.textContent, /165.*跨组可能重复.*未训练/)
  for (const [i, tab] of tabs.entries()) {
    tab.onclick()
    assert.equal(tab.attrs['aria-pressed'], 'true')
    assert.equal(tabs.filter((t) => t.attrs['aria-pressed'] === 'true').length, 1)
    const [a, b, summary] = panel.children
    assert.equal(summary.children[1].textContent, ['新增 −1', '新增 持平', '新增 +1'][i])
    assert.match(summary.children.at(-1).textContent, /各抽 9 条.*90 个位置/)
    for (const [arm, card] of [['A', a], ['B', b]]) {
      const name = 'Fresh-U' + (i + 1) + arm
      const { issued, marginal } = index[name].issuance
      const [, value, strip, button] = card.children
      assert.equal(value.children[0].textContent, marginal.outside_prior + ' / ' + issued)
      assert.equal(strip.children.length, issued)
      assert.equal(strip.children.filter((s) => s.className === 'et-fork').length, marginal.outside_prior)
      assert.equal(button.tag, 'button')
      assert.ok(button.attrs['aria-label'].includes(name))
      button.onclick()
      assert.deepEqual(draws.at(-1), [table.anchors.find((x) => x.dataset.eggDataset === name), 'all'])
    }
  }
  assert.equal(draws.length, 6)
})

test('only mount pairs with both table links and both loaded datasets', () => {
  const index = fixture()
  const table = tableFor(index)
  mountPriorPairs(table, {}, null)
  assert.equal(table.section, undefined)
  delete index['Fresh-U1A']
  table.anchors.shift()
  mountPriorPairs(table, index, null)
  const tabs = table.section.children[0].children.at(-1).children
  assert.deepEqual(tabs.map((tab) => tab.textContent), ['402'])
})
