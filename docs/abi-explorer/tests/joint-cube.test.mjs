import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'
import { cubeFromRows } from '../web/native-grid.mjs'

function rows() {
  const path = new URL('../../abi-contracts/dataset-quality.json', import.meta.url)
  const summary = JSON.parse(readFileSync(path, 'utf8')).versions[0].summary
  const block = summary.split('\n\n').find((s) => s.startsWith('| R518 · P1'))
  return block.split('\n').filter((_, i) => i !== 1)
    .map((row) => row.split('|').slice(1, -1).map((s) => s.trim()))
}

test('the documented R518 panel agrees with the two positive Native triples', () => {
  const { support, cells } = cubeFromRows(rows())
  assert.equal(cells.size, 8)
  assert.equal(support.j, 0.75)
  assert.equal(support.product, 8)
  assert.deepEqual([...cells].filter(([, v]) => v.accepted).map(([k]) => k), ['139,134,355', '212,200,359'])
})

test('missing, out-of-domain, undecided or repeated evidence is not scored', () => {
  assert.equal(cubeFromRows(rows().slice(1)), null)
  for (const [i, j, value] of [[1, 0, '366'], [2, 1, '134'], [1, 3, '未决'], [2, 2, '+3'], [0, 3, 'P3 · 355']]) {
    const r = rows()
    r[i][j] = value
    assert.equal(cubeFromRows(r), null)
  }
})
