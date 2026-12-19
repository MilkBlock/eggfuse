import assert from 'node:assert/strict'
import test from 'node:test'
import { readFileSync } from 'node:fs'
import { retainedSeries } from '../web/inventory.mjs'

function readFixture(file) {
  const m = JSON.parse(readFileSync(new URL('../replay/' + file + '.json', import.meta.url), 'utf8'))
  return { inventory: m, own: m.draws, shapeOwn: m.shape }
}
test('each retained inventory partitions raw rows without adding snapshots', () => {
  for (const file of ['inventory', 'expanded']) {
    const { segments, raw, kept, samples } = retainedSeries(readFixture(file))
    assert.equal(
      segments.reduce((v, [, n]) => v + n, 0),
      raw,
    )
    assert.equal(segments[2][1], kept)
    assert.equal(samples[2][3], kept)
    assert.equal(samples[3][3], samples[2][2])
  }
})
test('a missing index is not a measured zero', () => {
  assert.equal(retainedSeries(undefined), null)
  const data = readFixture('expanded')
  data.shapeOwn = { three: 0, fork3: 0 }
  assert.equal(retainedSeries(data).samples[3][3], 0)
})
test('contradictory denominators are rejected', () => {
  const data = readFixture('expanded')
  for (const bad of [
    { own: { ...data.own, late: data.own.fork + 1 } },
    { own: { ...data.own, all: 12 } },
    { shapeOwn: { three: 1, fork3: 2 } },
    { shapeOwn: { three: -1, fork3: 0 } },
    { shapeOwn: { three: false, fork3: 0 } },
  ])
    assert.throws(() => retainedSeries({ ...data, ...bad }))
})
