import assert from 'node:assert/strict'
import test from 'node:test'
import { nativeGrid, samplingInfo, showNativePanel } from '../web/explorer.js'

test('published samples and early issuances keep their original source display', () => {
  assert.deepEqual(samplingInfo(), { inline: '', sections: [] })
  const { inline, sections } = samplingInfo({ prefix: 'feeders', coverage_seed: 35717, draws: 24 })
  assert.match(inline, /前缀 feeders/)
  assert.match(inline, /覆盖种子 35717/)
  assert.doesNotMatch(inline, /交叉检查|优先|undefined|null/)
  assert.match(sections[0][1], /eligibility　未记录/)
  assert.match(sections[0][1], /prefer_novel　未记录/)
  assert.match(sections[0][1], /计划抽取 draws　24 条路径/)
})

test('prior ranking is independent of the within-batch priority and random playback', () => {
  const { inline, sections } = samplingInfo({
    prefer_novel: true,
    prefer_unseen: false,
    ranking_prior: { count: 165, first_seen_order: 'f'.repeat(64) },
  })
  assert.match(inline, /新祖先优先 开.*跨批新祖先优先 关/)
  assert.match(sections[1][1], /165 个祖先.*全部签发行/)
  assert.match(sections[1][1], /f{64}/)
})

test('cross_checks is a request cap, separate from observed attempts and outcomes', () => {
  const request = Object.freeze({
    prefix: 'shared',
    eligibility: 'visible',
    prefer_novel: false,
    coverage_seed: 35717,
    cross_checks: 4,
  })
  const { inline, sections } = samplingInfo(request)
  assert.match(inline, /筛选 visible/)
  assert.match(inline, /新祖先优先 关/)
  assert.match(inline, /交叉检查请求上限 4 组/)
  assert.match(sections[0][1], /coverage_seed　35717/)
  assert.match(sections[1][1], /请求上限 cross_checks　4 组/)
  assert.match(sections[1][1], /不能从上限推算成功数/)
  assert.match(sections[1][1], /attempted.*confirmed_rejections/)
})

test('explicit zero, enabled priority and future policy names stay visible', () => {
  const { inline, sections } = samplingInfo({
    prefix: 'future',
    eligibility: 'another',
    prefer_novel: true,
    coverage_seed: 0,
    cross_checks: 0,
  })
  assert.match(inline, /前缀 future.*筛选 another.*新祖先优先 开/)
  assert.match(inline, /覆盖种子 0.*请求上限 0 组/)
  assert.match(sections[0][1], /prefer_novel　开/)
  assert.match(sections[1][1], /cross_checks　0 组/)
})

// The signed pair is deliberately not the first cell in numeric menu order.
function example() {
  const first = '(1,2,1)', other = '(4,1,2)', second = '(2,5,1)', last = '(3,8,1)'
  const accepted = { accepted: true, credit: 1, final: 'a'.repeat(64) }
  const rejected = { accepted: false, credit: 0, final: 'b'.repeat(64) }
  return {
    source: { refs: [first, second] },
    nativePanel: {
      choices: 364,
      sha256: 'e'.repeat(64),
      outcomes: [
        { ids: [311, 0], refs: [first, second], ...accepted },
        { ids: [7, 359], refs: [other, last], ...accepted },
        { ids: [311, 359], refs: [first, last], ...rejected },
        { ids: [7, 0], refs: [other, second], ...rejected },
      ],
    },
  }
}

test('the four observations occupy their real zero-based coordinates in the full public domain', () => {
  const { nativePanel, source } = example()
  const matrix = nativeGrid(nativePanel, source.refs)
  assert.deepEqual(matrix.rows, [7, 311])
  assert.deepEqual(matrix.columns, [0, 359])
  assert.equal(matrix.total, 132496)
  assert.deepEqual(matrix.cells.flat().map((c) => nativePanel.outcomes.indexOf(c)), [3, 1, 0, 2])
  assert.equal(matrix.cells[1][0], matrix.signed)
})

test('joint support counts unique positive choices, independent of credit magnitude and final-state equality', () => {
  for (const item of [example(), siblingExample(false), siblingExample(true), tupleExample()]) {
    const { nativePanel, source } = item
    nativePanel.outcomes[1].credit = 37
    const { tested, support, width } = nativeGrid(nativePanel, source.refs)
    assert.equal(tested, 4)
    assert.equal(support.successes, 2)
    assert.deepEqual(support.marginals, width === 5 ? [1, 1, 2, 2, 1] : [2, 2])
    assert.equal(support.product, 4)
    assert.equal(support.j, 0.5)
    assert.deepEqual(support.byRow.get(311), [0])
    assert.deepEqual(support.byRow.get(7), [359])
  }
})

test('unmatched, missing, duplicated or inconsistent evidence cannot populate the card', () => {
  for (const mutate of [
    (p) => p.outcomes.pop(),
    (p) => (p.outcomes[2] = p.outcomes[1]),
    (p) => (p.outcomes[3].refs[0] = '(1,1,1)'),
    (p) => (p.outcomes[2].ids[1] = 364),
    (p) => (p.outcomes[2].credit = null),
    (p) => (p.outcomes[2].credit = 1),
    (p) => (p.outcomes[3].accepted = true),
    (p) => (p.outcomes[1].final = 'c'.repeat(64)),
    (p) => (p.outcomes[1].final = 'invalid'),
    (p) => (p.sha256 = ''),
  ]) {
    const { nativePanel, source } = example()
    mutate(nativePanel)
    assert.equal(nativeGrid(nativePanel, source.refs), null)
  }
  assert.equal(nativeGrid(example().nativePanel, ['wrong', 'pair']), null)
})

function nativeElements() {
  // Only the four evidence elements exist here. A call into the player or graph would fail.
  function node(tag) {
    return {
      tag,
      children: [],
      textContent: '',
      append(...values) {
        this.children.push(...values)
      },
      replaceChildren(...values) {
        this.children = values
      },
      setAttribute(k, v) {
        this[k] = v
      },
      get text() {
        return this.textContent + this.children.map((v) => v.text ?? v).join('')
      },
    }
  }
  const nativePanel = { ...node('section'), ownerDocument: { createElement: node } }
  const nativeGrid = node('table'),
    nativeDetail = node('div'),
    nativeCoverage = node('p')
  const elements = { nativePanel, nativeGrid, nativeDetail, nativeCoverage }
  const root = { getElementById: (id) => elements[id] }
  return { root, ...elements }
}

test('coverage distinguishes a fully checked two-choice menu from a sampled subdomain', () => {
  const { root, nativeCoverage } = nativeElements()
  const item = example()
  item.nativePanel.choices = 2
  for (const cell of item.nativePanel.outcomes) {
    cell.ids = [Number(cell.ids[0] === 311), Number(cell.ids[1] === 359)]
    cell.refs = cell.ids.map((id) => 'ref-' + id)
  }
  item.source.refs = item.nativePanel.outcomes[0].refs
  showNativePanel(root, item)
  assert.match(nativeCoverage.text, /4 \/ 4.*已覆盖全域/)
  assert.doesNotMatch(nativeCoverage.text, /未穷举全域/)
})

test('cell clicks change only the details, and a sample without evidence clears every result', () => {
  const { root, nativePanel, nativeGrid, nativeDetail, nativeCoverage } = nativeElements()
  const item = example()
  const original = structuredClone(item)
  showNativePanel(root, item)
  assert.equal(nativePanel.hidden, false)
  assert.match(nativeCoverage.text, /4 \/ 132,496.*364²/)
  assert.match(nativeCoverage.text, /未穷举全域.*受检子域 J = 1 − 2 \/ 4 = 0.50/)
  assert.match(nativeCoverage.text, /仅计末步正贡献.*成功组合 2 个.*2 × 2 = 4/)
  assert.match(nativeDetail.text, /固定 P1 · 311 后，P2 从 2 项缩至 1 项（下标 0）/)
  assert.match(nativeDetail.text, /当前签发 · 成功.*贡献 1/)
  const buttons = nativeGrid.children
    .slice(1)
    .flatMap((r) => r.children.slice(1).map((td) => td.children[0]))
  const selected = () => buttons.filter((b) => b['aria-pressed'] === 'true')
  assert.deepEqual(selected(), [buttons[2]])
  for (const [index, title] of ['交换 P1', '另一正例', '当前签发', '交换 P2'].entries()) {
    buttons[index].onclick()
    assert.deepEqual(selected(), [buttons[index]])
    assert.ok(nativeDetail.text.includes(title))
    const cell = original.nativePanel.outcomes[[3, 1, 0, 2][index]]
    for (const ref of cell.refs) assert.ok(nativeDetail.text.includes(ref))
    assert.ok(nativeDetail.text.includes(cell.final.slice(0, 12)))
    if (!cell.accepted) assert.match(nativeDetail.text, /Binding 拒绝.*贡献 0/)
    if (index === 1) assert.match(nativeDetail.text, /与签发终图相同/)
  }
  assert.deepEqual(item, original)
  showNativePanel(root, tupleExample())
  assert.match(nativeCoverage.text,/364⁵.*固定 P1、P2、P5.*两正例终图不同/)
  assert.match(nativeCoverage.text, /受检子域 J = 1 − 2 \/ 4 = 0.50.*1 × 1 × 2 × 2 × 1 = 4/)
  assert.match(nativeDetail.text, /固定 P3 · 311 后，P4 从 2 项缩至 1 项（下标 0）/)
  assert.match(nativeGrid.text,/P4 · 0.*P3 · 7/)
  const control=nativeGrid.children[1].children[1].children[0]
  assert.equal(control['aria-label'],'P3 7，P4 0，Binding 拒绝')
  control.onclick()
  assert.match(nativeDetail.text,/交换 P3.*贡献 0/)
  assert.match(nativeDetail.text, /受检正例中，固定 P3 · 7 后，P4 从 2 项缩至 1 项（下标 359）/)
  showNativePanel(root, { source: { refs: [] } })
  assert.equal(nativePanel.hidden, true)
  assert.equal(nativeCoverage.text, '')
  assert.equal(nativeGrid.text, '')
  assert.equal(nativeDetail.text, '')
})

function siblingExample(fixedFinal) {
  const item = example()
  Object.assign(item.nativePanel, { varying: [1, 2], bothSigned: true, fixedFinal })
  if (!fixedFinal) item.nativePanel.outcomes[1].final = 'c'.repeat(64)
  return item
}

test('two signed positives require the matching explicit final-state relation in both replay directions', () => {
  for (const fixed of [false, true]) {
    const { nativePanel: panel, source } = siblingExample(fixed)
    const matrix = nativeGrid(panel, source.refs)
    assert.equal(matrix.total, 364 ** 2)
    assert.deepEqual(matrix.slots, [0, 1])
    assert.equal(matrix.signed, panel.outcomes[0])
    assert.equal(matrix.cells[0][1], panel.outcomes[1])
    const [a, b, c, d] = panel.outcomes
    assert.equal(nativeGrid({ ...panel, outcomes: [b, a, d, c] }, b.refs).signed, b)
    for (const change of [
      (p) => delete p.bothSigned,
      (p) => delete p.fixedFinal,
      (p) => delete p.varying,
      (p) => (p.bothSigned = false),
      (p) => (p.bothSigned = 1),
      (p) => (p.fixedFinal = String(fixed)),
      (p) => (p.fixedFinal = !fixed),
      (p) => (p.varying = [2, 1]),
      (p) => (p.varying = [1, 2, 3]),
      (p) => (p.outcomes = [a, c, b, d]),
      (p) => (p.outcomes[1].refs[1] = 'other'),
      (p) => (p.outcomes[2].credit = 1),
      (p) => (p.outcomes[3].accepted = true),
      (p) => (p.outcomes[3].final = ''),
    ]) {
      const bad = structuredClone(panel)
      change(bad)
      assert.equal(nativeGrid(bad, source.refs), null)
    }
  }
  for (const item of [example(), tupleExample()]) {
    assert.equal(nativeGrid({ ...item.nativePanel, bothSigned: true }, item.source.refs), null)
  }
})

test('signed siblings and rejected exchanges display distinct evidence without changing the replay', () => {
  const { root, nativePanel, nativeGrid, nativeDetail, nativeCoverage } = nativeElements()
  for (const fixed of [true, false]) {
    const item = siblingExample(fixed)
    const before = structuredClone(item)
    showNativePanel(root, item)
    assert.equal(nativePanel.hidden, false)
    const relation = fixed ? '相同' : '不同'
    assert.ok(nativeCoverage.text.includes('两正例均已签发 · 两原配终图' + relation))
    assert.match(nativeDetail.text, /当前签发 · 成功/)
    const row = nativeGrid.children[1]
    row.children[2].children[0].onclick()
    assert.match(nativeDetail.text, /另一签发正例 · 成功/)
    assert.ok(nativeDetail.text.includes('与当前终图' + relation))
    row.children[1].children[0].onclick()
    assert.match(nativeDetail.text, /交换 P1 · Binding 拒绝.*交叉对照，回放不变/)
    assert.deepEqual(item, before)
    delete item.nativePanel.bothSigned
    showNativePanel(root, item)
    assert.equal(nativePanel.hidden, true)
    assert.equal(nativeCoverage.text + nativeDetail.text + nativeGrid.text, '')
  }
})

test('pair reservation and protection remain distinct from missing settings', () => {
  const { inline, sections } = samplingInfo({
    prefer_novel: true,
    reserve_first: true,
    protect_pairs: true,
    cross_panel: false,
  })
  assert.match(inline, /预留配对.*保护配对祖先/)
  assert.match(sections[0][1], /reserve_first　开/)
  assert.match(sections[0][1], /protect_pairs　开/)
  assert.match(sections[0][1], /cross_panel　关/)
  assert.doesNotMatch(samplingInfo({}).sections[0][1], /reserve_first|protect_pairs/)
})

function tupleExample(){
  const item = example()
  const panel=item.nativePanel
  panel.varying=[3,4]
  panel.fixedFinal=false
  for(const cell of panel.outcomes) {
    cell.refs=['(1,76,1)','(1,78,1)',...cell.refs,'(1,0,0)']
    cell.ids=[21,22,...cell.ids,25]
  }
  panel.outcomes[1].final='c'.repeat(64)
  item.source.refs=[...panel.outcomes[0].refs]
  return item
}

test('five-parent controls vary only P3 and P4, with distinct positive final states',()=>{
  const {source,nativePanel:panel}=tupleExample()
  const result=nativeGrid(panel,source.refs)
  assert.equal(result.total,364**5)
  assert.deepEqual(result.slots,[2,3])
  assert.equal(result.cells[1][0],panel.outcomes[0])
  assert.deepEqual(result.cells.flat().map(x=>x.accepted),[false,true,true,false])
  for(const change of [
    p=>p.outcomes[1].final=p.outcomes[0].final, p=>p.fixedFinal=true, p=>p.varying=[3,5],
    p=>p.outcomes[3].ids[0]++, p=>p.outcomes[1].refs[4]='unexpected',p=>p.outcomes[3].accepted=true,
    p=>p.outcomes[2].ids[3]=p.outcomes[0].ids[3],p=>p.outcomes[0].ids.length--,
  ]){
    const copy=structuredClone(panel)
    change(copy)
    assert.equal(nativeGrid(copy,source.refs),null)
  }
})

test('third-slot priority is never inferred from the sampler name', () => {
  const settings = {prefix: 'tuples', finish_pair: true}
  assert.doesNotMatch(samplingInfo(settings).inline, /第三槽优先/)
  for (const flag of [false,true]) {
    const description = samplingInfo({...settings, complete_third:flag})
    const label = flag ? '开' : '关'
    assert.ok(description.inline.includes('第三槽优先 '+label))
    assert.ok(description.sections[0][1].includes('complete_third　'+label))
  }
})
