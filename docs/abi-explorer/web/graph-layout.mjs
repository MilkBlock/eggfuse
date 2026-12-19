// This module only transforms public projection rows into a DOT description.
// Row indices always refer to the caller's original array, including after folding.
const palettes = [
  ['#dae4ff', '#869bca'],
  ['#d3f1e8', '#7bb7a6'],
  ['#f2e5ff', '#b599cd'],
  ['#fce9c9', '#cfaa69'],
  ['#e7f0f8', '#90abc3'],
  ['#dceff6', '#89b9cd'],
]
const tones = {
  goal: ['#ffe1f4', '#b94c92', '#7d2361'],
  now: ['#006f64', '#006258', '#ffffff'],
  bound: ['#7160bd', '#5941a6', '#ffffff'],
  other: ['#fff0d2', '#d18a28', '#884405'],
  plain: ['#ffffff', '#a0b2b6', '#1f393d'],
}
const limits = {
  focus: { alternatives: 3, goals: 6, context: 7 },
  near: { alternatives: 10, goals: Infinity, context: 34 },
  all: { alternatives: Infinity, goals: Infinity, context: Infinity },
}

function colors(sort) {
  let code = 0
  for (const ch of sort) code = (code * 31 + ch.codePointAt(0)) >>> 0
  return palettes[code % palettes.length]
}

function label(text) {
  return String(text)
    .replace(/[\u0000-\u001f]/g, ' ')
    .replaceAll('\\', '\\\\')
    .replaceAll('"', '\\"')
}

function append(index, key, value) {
  if (!index.has(key)) index.set(key, [])
  index.get(key).push(value)
}

function indexRows(rows) {
  const byId = new Map(),
    members = new Map(),
    consumers = new Map(),
    goals = []
  const nodes = rows.map((row, i) => {
    byId.set(row.id, i)
    const eq = row.links.find(([tag]) => tag === '结果')?.[1]
    // Unpublished outputs must never be merged into a shared "unknown" class.
    const key = eq ?? Symbol()
    const inputs = row.links.filter(([tag]) => tag !== '结果')
    append(members, key, i)
    if (row.goal) goals.push(i)
    for (const [, c] of inputs) append(consumers, c, i)
    return { row, i, eq, key, inputs }
  })
  return { nodes, byId, members, consumers, goals }
}

// Prefer targets directly touching the current port, then targets connected
// to the selected prefix. Grow a connected slice through published fields only.
function chooseGoals(graph, seeds, cap) {
  const { goals, nodes } = graph
  if (goals.length <= cap) return new Set(goals)
  const classes = new Map()
  const selected = new Set()
  function visit(i, weight) {
    for (const [, c] of nodes[i].row.links) classes.set(c, Math.max(classes.get(c) || 0, weight))
    if (nodes[i].row.goal) selected.add(i)
  }
  for (const [i, weight] of seeds) visit(i, weight)
  while (selected.size < cap) {
    let best,
      high = -1
    for (const i of goals) {
      if (selected.has(i)) continue
      const score = nodes[i].row.links.reduce((sum, [, c]) => sum + (classes.get(c) || 0), 0)
      if (score > high) {
        best = i
        high = score
      }
    }
    visit(best, 2)
  }
  return selected
}

function project(graph, params) {
  const { mode, current, bound, other, pin } = params
  const { nodes, byId, members, consumers } = graph
  const limit = limits[mode]
  const alternatives = other.slice(0, limit.alternatives)
  const visible = new Set(),
    tone = new Map(),
    seeds = new Map()
  function mark(ids, name, weight) {
    for (const id of ids) {
      if (!byId.has(id)) continue
      const i = byId.get(id)
      visible.add(i)
      if (name && !tone.has(i)) tone.set(i, name)
      if (weight && !seeds.has(i)) seeds.set(i, weight)
    }
  }
  mark([pin], null, 16)
  mark(current, 'now', 12)
  mark(bound, 'bound', 1)
  mark(alternatives, 'other', 0)
  const siblings = new Set(other.map((id) => byId.get(id)))
  const goals = chooseGoals(graph, seeds, limit.goals)
  for (const i of goals) {
    visible.add(i)
    tone.set(i, 'goal')
  }
  if (mode === 'near') {
    // Expanding the neighbourhood should never remove context already in focus.
    for (const i of project(graph, { ...params, mode: 'focus' }).visible) visible.add(i)
  }
  if (mode === 'all') {
    for (const node of nodes) visible.add(node.i)
  } else {
    if (!visible.size) {
      const linked = nodes.filter((n) => n.inputs.length)
      for (const n of (linked.length ? linked : nodes).slice(0, 4)) visible.add(n.i)
    }
    const roots = [...visible].map((i) => nodes[i])
    // A long binding already fills most of the canvas. Reduce the *optional*
    // context in that case. Explicit selections and repeated slots stay intact.
    const budget = mode === 'near' ? limit.context : Math.max(1, Math.min(limit.context, 12 - roots.length))
    const cap = visible.size + budget
    function add(ids = [], count = Infinity) {
      for (const i of ids) {
        if (visible.size >= cap || !count) break
        if (visible.has(i) || siblings.has(i) || (nodes[i].row.goal && !goals.has(i))) continue
        visible.add(i)
        count--
      }
    }
    for (const n of roots) {
      for (const [, c] of n.inputs) {
        const sources = members.get(c)
        if (!sources?.some((i) => visible.has(i))) add(sources, 1)
      }
    }
    for (const n of roots) add(members.get(n.key), 1)
    for (const n of roots) add(consumers.get(n.key), 2)
    for (const n of [...visible].map((i) => nodes[i])) {
      for (const [, c] of n.inputs) {
        const group = members.get(c)
        if (mode === 'near') {
          add(group)
          add(consumers.get(c), 3)
        } else if (!group?.some((i) => visible.has(i))) add(group, 1)
      }
      if (mode === 'near') add(consumers.get(n.key))
    }
  }
  const shown = other.filter((id) => visible.has(byId.get(id)))
  for (const id of shown) {
    const i = byId.get(id)
    if (!tone.has(i)) tone.set(i, 'other')
  }
  return { visible, tone, alternatives: shown, goals }
}

// Dashed Binding arrows annotate concrete ports independently of E-class edges.
function bindingLines(graph, selection, { recipe, current, bound }) {
  const parts = [
    `binding [label="Binding   ·   R${label(recipe)}",style="rounded,dashed,filled",fillcolor="#f3fbfa",color="#6a9c93",fontcolor="#25574c",margin=".18,.12"];`,
  ]
  function mark(id, slot, color) {
    const i = graph.byId.get(id)
    if (selection.visible.has(i)) {
      parts.push(
        `binding -> n${i} [label=" ${slot} ", style=dashed, color="${color}", fontcolor="${color}", arrowsize=.52, penwidth=1.4];`,
      )
    }
  }
  bound.forEach((id, i) => mark(id, 'P' + (i + 1), tones.bound[1]))
  const slot = 'P' + (bound.length + 1)
  current.forEach((id) => mark(id, slot, tones.now[1]))
  selection.alternatives.forEach((id) => mark(id, slot + ' ?', tones.other[1]))
  return parts
}

function portLine({ i, row }, tone) {
  const [fill, stroke, ink] = tones[tone || 'plain']
  // Addresses can exceed Number.MAX_SAFE_INTEGER. Keep the exact string in the tooltip.
  const ref = row.id.replace(/^\((-?\d{8,})(,.*)$/, (_, owner, tail) => '(…' + owner.slice(-5) + tail)
  const subtitle = row.goal ? 'Δ ' + row.id.slice(1) : ref
  const text = row.label.length > 32 ? row.label.slice(0, 30) + '…' : row.label
  return `n${i} [id="port-${i}", class="port-${tone || 'plain'}", label="${label(text)}\\n${label(subtitle)}", color="${stroke}", fillcolor="${fill}", fontcolor="${ink}", tooltip="${label(row.label + ' ' + row.id)}"];`
}

function clusterLines(graph, groups, tone) {
  const parts = []
  for (const [key, members] of groups) {
    const { i, row, eq } = members[0]
    const [bg, border] = eq ? colors(row.sort) : ['#eff2f3', '#abb9bc']
    const text = eq ? row.sort + ' · ' + eq : '未公开等价类'
    const hidden = graph.members.get(key).length - members.length
    const caption = label(text + (hidden ? '  +' + hidden : ''))
    parts.push(
      `subgraph cluster_${i} { graph [margin=10, style="dashed,rounded,filled", color="${border}", fillcolor="${bg}", label="${caption}", fontname="Helvetica", fontsize=10, fontcolor="#3d565b", penwidth=1.15, labeljust=l];`,
    )
    for (const node of members) parts.push(portLine(node, tone.get(node.i)))
    parts.push('}')
  }
  return parts
}

function inputLines(graph, groups, tone) {
  const parts = [],
    stubs = new Map()
  for (const members of groups.values()) {
    for (const { i, inputs, eq } of members) {
      for (const [tag, c] of inputs) {
        let target,
          clip = ''
        if (groups.has(c)) {
          const j = groups.get(c)[0].i
          target = 'n' + j
          if (c !== eq) clip = ',lhead=cluster_' + j
        } else {
          if (!stubs.has(c)) {
            const name = 'stub' + stubs.size
            stubs.set(c, name)
            const hint = graph.members.has(c) ? '… ' + c : c
            parts.push(
              `${name} [label="${label(hint)}",shape=ellipse,style="dashed,filled",fontsize=11,margin=".07,.04",fillcolor="#f9fcfb",color="#a4b8b7",fontcolor="#506467",height=.35];`,
            )
          }
          target = stubs.get(c)
        }
        const color = tone.has(i) ? tones[tone.get(i)][1] : '#839895'
        parts.push(`n${i} -> ${target} [label=" ${label(tag.slice(2))} ",color="${color}"${clip}];`)
      }
    }
  }
  return parts
}

export function layout(params) {
  const graph = indexRows(params.rows)
  const selection = project(graph, params)
  const { visible, tone, goals } = selection
  const groups = new Map()
  for (const i of visible) append(groups, graph.nodes[i].key, graph.nodes[i])
  const columns = Math.max(3, Math.ceil(Math.sqrt(groups.size)))
  // A wide canvas has room for a dependency chain. Keep a large fan of
  // parallel Binding arrows side by side instead of stacking all its ports.
  const horizontal =
    params.mode === 'focus' &&
    params.landscape &&
    (!params.binding || params.current.length + params.bound.length + selection.alternatives.length <= 4)
  const parts = [
    'digraph G {',
    `graph [compound=true, bgcolor="transparent", outputorder=edgesfirst, nodesep=.26, ranksep=.58, pad=.15, fontname="Helvetica", pack=12, packmode="array${columns}", splines=polyline, concentrate=false];`,
    'node [shape=box, style="rounded,filled", fontname="Helvetica", fontsize=13, penwidth=1.15, margin=".16,.10", height=.4];',
    'edge [arrowsize=.64, color="#839895", fontname="Helvetica", fontsize=10, fontcolor="#617986", penwidth=1.24];',
  ]
  if (horizontal) parts.push('graph [rankdir=LR, nodesep=.19, ranksep=.35];')
  if (params.binding && params.mode !== 'all') parts.push(...bindingLines(graph, selection, params))
  parts.push(...clusterLines(graph, groups, tone), ...inputLines(graph, groups, tone), '}')
  return {
    dot: parts.join('\n'),
    shown: visible.size,
    total: graph.nodes.length,
    classes: [...groups.values()].filter((members) => members[0].eq).length,
    goalShown: goals.size,
    goalTotal: graph.goals.length,
    otherShown: selection.alternatives.length,
    otherTotal: params.other.length,
  }
}
