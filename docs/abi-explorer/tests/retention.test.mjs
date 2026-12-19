import assert from 'node:assert/strict'
import test from 'node:test'
import { mountRetention, retentionSeries, thirdSeries } from '../web/retention.mjs'

const gap = (lost = 0, by_reason = {}, multiple = []) => ({ lost, by_reason, multiple })
function report() {
  return {
    version: 'ds_slot_retention_v1',
    losses: {
      branching: { candidates: 4, selected: 4, productive: 4, issued: 0 },
      candidates_to_selected: gap(),
      selected_to_productive: gap(),
      productive_to_issued: gap(4, { repeat_ancestry: 4 }),
    },
  }
}

test('all four fork groups survive discovery before the ancestry filter removes them', () => {
  const input = report()
  const before = structuredClone(input)
  const steps = retentionSeries(input)
  assert.deepEqual(steps.map((s) => s.groups), [4, 4, 4, 0])
  assert.deepEqual(steps.map((s) => s.lost), [0, 0, 0, 4])
  assert.deepEqual(steps[3].reasons, [{ groups: 4, label: '祖先重复', raw: 'repeat_ancestry' }])
  assert.deepEqual(input, before)
})

test('stage attribution distinguishes unselected, nonproductive and unprojectable groups', () => {
  const input = report()
  input.losses.branching = { candidates: 5, selected: 4, productive: 3, issued: 1 }
  input.losses.candidates_to_selected = gap(1, { not_selected: 1 })
  input.losses.selected_to_productive = gap(1, { 'no gain': 1 })
  input.losses.productive_to_issued = gap(2, {
    'no published Apply outputs': 1,
    'other reason': 1,
  })
  const steps = retentionSeries(input)
  assert.deepEqual(steps.flatMap((s) => s.reasons.map((r) => r.label)), [
    '未选中', '无增益', '无已发布的 Apply 输出', 'other reason',
  ])
})

test('mixed causes explain one shared loss, never an extra group per reason', () => {
  const input = report()
  input.losses.productive_to_issued = gap(4, { repeat_cell: 1, multiple: 3 }, [
    { groups: 2, reasons: ['no gain', 'repeat_ancestry'] },
    { groups: 1, reasons: ['repeat_ancestry', 'no published Apply outputs'] },
  ])
  const last = retentionSeries(input).at(-1)
  assert.deepEqual(last.reasons.map((r) => r.groups), [1, 2, 1])
  assert.equal(last.reasons[1].label, '多种原因（无增益、祖先重复）')
  assert.equal(last.reasons.reduce((sum, r) => sum + r.groups, 0), last.lost)
})

test('incomplete or inconsistent counts never become a chart of zeros', () => {
  assert.equal(retentionSeries(), null)
  assert.equal(retentionSeries({ version: 'unknown', losses: report().losses }), null)
  for (const change of [
    (l) => delete l.branching.issued,
    (l) => (l.branching.candidates = true),
    (l) => (l.branching.productive = 5),
    (l) => (l.branching.issued = -1),
    (l) => delete l.candidates_to_selected,
    (l) => (l.selected_to_productive.lost = false),
    (l) => (l.productive_to_issued = gap(4, { repeat_ancestry: 2 })),
    (l) => (l.productive_to_issued = gap(4, { multiple: 4 })),
    (l) => (l.productive_to_issued = gap(4, { multiple: 4 }, [{ groups: 4, reasons: ['a', 'a'] }])),
  ]) {
    const input = report()
    change(input.losses)
    assert.equal(retentionSeries(input), null)
  }
})

function node(tag) {
  return {
    tag,
    style: {},
    children: [],
    textContent: '',
    classList: { add() {} },
    ownerDocument: { createElement: node },
    append(...values) {
      this.children.push(...values)
    },
    replaceChildren(...values) {
      this.children = values
    },
    setAttribute(name, value) {
      this[name] = value
    },
    get text() {
      return this.textContent + this.children.map((c) => c.text).join('')
    },
  }
}

test('one candidate baseline scales all bars, distinguishes measured zero and clears stale data', () => {
  const root = node('section')
  const input = report()
  input.losses.branching.selected = input.losses.branching.productive = 3
  input.losses.candidates_to_selected = gap(1, { not_selected: 1 })
  input.losses.productive_to_issued = gap(3, { repeat_ancestry: 3 })
  mountRetention(root, input)
  assert.equal(root.hidden, false)
  assert.match(root.text, /候选 → 抽中.*未选中.*有贡献 → 签发.*祖先重复/)
  const widths = () =>
    root.children[1].children.map((li) => li.children[1].children.map((x) => x.style.width))
  assert.deepEqual(widths(), [['100%', '0%'], ['75%', '25%'], ['75%', '0%'], ['0%', '75%']])
  input.losses.candidates_to_selected = gap()
  input.losses.productive_to_issued = gap()
  input.losses.branching = { candidates: 0, selected: 0, productive: 0, issued: 0 }
  mountRetention(root, input)
  assert.equal(root.hidden, false)
  assert.match(root.text, /未观察到此类分叉/)
  assert.deepEqual(widths().flat(), Array(8).fill('0%'))
  input.losses.branching = { candidates: 2, selected: 2, productive: 2, issued: 2 }
  mountRetention(root, input)
  assert.match(root.text, /均保留至签发/)
  mountRetention(root, null)
  assert.equal(root.hidden, true)
  assert.equal(root.children.length, 0)
})

test('third-slot losses never inherit a last-slot exclusion reason', () => {
  const r = report()
  const group = (branching) => ({third:{branching}})
  r.stages = {candidates:group(4), selected:group(4), productive:group(4), issued:group(3)}
  const t = thirdSeries(r)
  assert.deepEqual(t.map(s=>s.groups),[4,4,4,3])
  assert.equal(t[3].lost,1)
  assert.deepEqual(t[3].reasons,[])
  r.stages.issued = group(5)
  assert.equal(thirdSeries(r), null)
})
