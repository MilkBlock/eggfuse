import { mountGraph } from './graph-panel.js'
import { tupleHint } from './tuple-hints.mjs'

// The token sequence owns playback. Navigation and release filters belong to the host page.
export function mountSequence(root, { onBranch, onChange, view = 'focus', target = false }) {
  const $ = (id) => root.querySelector('#' + id)
  const put = (id, v) => {
    $(id).textContent = v
  }
  const el = (tag, text = '', cls = '') => {
    const n = document.createElement(tag)
    n.textContent = text
    n.className = cls
    return n
  }

  let item,
    tokens,
    position = 0,
    mode = view,
    focus = '',
    playing = 0,
    rows = []
  const graph = mountGraph(root, { pinpoint, onError: stop })
  $('target').checked = target
  for (const b of $('scope').children) b.setAttribute('aria-pressed', String(b.dataset.mode === mode))

  function display(record, step = null, slot = null) {
    stop()
    item = record
    tokens = item.groups[0].tokens
    const forkIndex = tokens.findLastIndex((t) => t.options?.length > 1)
    position =
      step !== null && Number.isInteger(step) && step >= 0 && step < tokens.length
        ? step
        : forkIndex >= 0
          ? forkIndex
          : tokens.findIndex((t) => t.kind === 'ref')
    if (slot !== null) position = tokens.findIndex((t) => t.slot === slot)
    if (position < 0) position = 0
    $('tokens').replaceChildren(
      ...tokens.map((t, i) => {
        const b = el(
          'button',
          '',
          'token ' + (t.kind === 'recipe' ? 'recipe' : t.kind === 'ref' ? 'ref' : 'control'),
        )
        if (t.slot) b.append(el('small', 'P' + t.slot))
        b.append(document.createTextNode(t.text))
        if (t.options?.length > 1) {
          b.classList.add('fork')
          b.dataset.n = '×' + t.options.length
          b.title = '第 ' + t.slot + ' 槽 · 观察到 ' + t.options.length + ' 个不同后继'
        }
        b.setAttribute('aria-label', (t.slot ? '第 ' + t.slot + ' 槽 ' : '') + t.text)
        b.onclick = () => {
          stop()
          select(i)
        }
        return b
      }),
    )
    select(position)
  }
  function select(i) {
    position = Math.min(tokens.length - 1, Math.max(0, i))
    focus = ''
    const t = tokens[position]
    const before = tokens.slice(0, position).filter((t) => t.kind === 'ref')
    const total = item.source.refs.length
    for (const [j, b] of [...$('tokens').children].entries()) {
      if (j === position) b.setAttribute('aria-current', 'step')
      else b.removeAttribute('aria-current')
    }
    $('prev').disabled = position === 0
    $('next').disabled = position === tokens.length - 1
    put('counter', position + 1 + ' / ' + tokens.length)
    put(
      'step',
      t.slot
        ? '第 ' + t.slot + ' 槽  /  共 ' + total + ' 槽'
        : {
            recipe: '规则选择',
            control: '确定性签发',
            compose: '开始组合',
            cell: '选择已执行实例',
            commit: '提交组合',
            goal: '事后目标 · 仅作对照',
          }[t.kind] || '规范动作',
    )
    put('verb', t.kind === 'ref' ? 'port' + t.text : t.text)
    const hints = {
      ref: '依次读取来源、操作位置和版本。绑定时公开图保持不变。',
      recipe: '选择调用规则，再按声明顺序绑定 ' + total + ' 个外部父槽。',
      control: '父槽齐备，自动签发请求。此时还不能读到新输出。',
      goal:
        '归档中有 ' +
        item.frames[1].rows.length +
        ' 条目标输出。聚焦模式只显示相关行。没有完整后继快照或新端口的精确地址。',
      compose: '在已发布的历史调用中选择组合成员，端口图保持不变。',
      cell: '这里的数字是调用实例的来源编号。只高亮该实例仍可见的输出。',
      commit: '提交已选成员供核验。注册定义不会重新发布历史端口。',
    }
    put('hint', hints[t.kind] + (t.size ? ' 当步候选数 ' + t.size + '。' : ''))
    put('progress', before.length + ' / ' + total)
    $('bound').replaceChildren(
      ...before.map((v) => {
        const b = el('button')
        b.append(el('small', 'P' + v.slot), el('span', v.text))
        b.onclick = () => {
          stop()
          select(tokens.indexOf(v))
        }
        return b
      }),
    )
    if (!before.length) $('bound').append(el('p', '还没有绑定父槽。'))
    const opts = t.options || []
    put('width', opts.length ? opts.length + ' 个后继' : '—')
    put(
      'forkhint',
      opts.length > 4 && mode === 'focus'
        ? '图中优先显示 3 个其他分支，列表可切换全部 ' + opts.length + ' 个后继。'
        : opts.length > 1
          ? '同一前缀下的实测选择。点选其他地址切换到对应样本。'
          : opts.length
            ? '该前缀只观察到一个后继。'
            : '选择 P 槽查看实测后继。带 × 的槽存在分叉。',
    )
    $('forks').replaceChildren(
      ...opts.map((o) => {
        const selected = o.ref === t.text,
          b = el('button')
        b.setAttribute('aria-pressed', String(selected))
        b.append(
          el('span', o.ref),
          el('small', (selected ? '当前 · ' : '') + o.count + ' 条' + (selected ? '' : ' ↗')),
        )
        b.onclick = () => {
          if (!selected) onBranch(o.id, t.slot)
          else pinpoint(o.ref)
        }
        return b
      }),
    )
    $('forks').scrollTop = 0
    $('target').disabled = t.kind === 'goal'
    $('target').checked = t.kind === 'goal' || target
    put('nodeinfo', '点选图中的节点，查看精确引用和参数。')
    draw()
  }
  function stop() {
    clearInterval(playing)
    playing = 0
    put('play', '▶ 播放')
  }
  function play() {
    if (playing) {
      stop()
      return
    }
    if (position === tokens.length - 1) select(0)
    put('play', 'Ⅱ 暂停')
    playing = setInterval(() => {
      if (!graph.busy()) select(position + 1)
      if (position === tokens.length - 1) stop()
    }, 1450)
  }

  $('prev').onclick = () => {
    stop()
    select(position - 1)
  }
  $('next').onclick = () => {
    stop()
    select(position + 1)
  }
  $('play').onclick = play

  function handleKey(e) {
    if (!item || root.hidden || e.target.matches('select,input') || e.metaKey || e.ctrlKey || e.altKey) return
    if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') {
      e.preventDefault()
      stop()
      select(position + (e.key === 'ArrowRight' ? 1 : -1))
    } else if (e.code === 'Space' && !e.target.matches('button')) {
      e.preventDefault()
      play()
    }
  }
  function pinpoint(id) {
    stop()
    const r = rows.find((v) => v.id === id)
    if (!r) return
    focus = focus === id ? '' : id
    put(
      'nodeinfo',
      r.label +
        '  ' +
        r.id +
        '  ·  表 ' +
        r.table +
        '\n' +
        (r.links.map(([k, v]) => k + ' ' + v).join('  ·  ') || '没有公开等价类') +
        (r.omitted ? '\n另有 ' + r.omitted + ' 个字段未提供等价关系。' : ''),
    )
    draw()
  }
  function setMode(next) {
    mode = next
    for (const b of $('scope').children) b.setAttribute('aria-pressed', String(b.dataset.mode === mode))
    select(position)
  }
  $('target').onchange = () => {
    stop()
    target = $('target').checked
    draw()
  }
  for (const b of $('scope').children) b.onclick = () => setMode(b.dataset.mode)
  $('hidden').onclick = () => setMode(mode === 'all' ? 'focus' : 'all')

  function includeGoal() {
    return tokens[position].kind === 'goal' || $('target').checked
  }
  function draw() {
    const t = tokens[position]
    const current = t.kind === 'goal' ? [] : t.refs
    const bound = tokens
      .slice(0, position)
      .filter((v) => v.kind === 'ref')
      .flatMap((v) => v.refs)
    const other = (t.options || []).map((o) => o.ref).filter((r) => !current.includes(r))
    const goal = includeGoal()
    const note = goal ? tupleHint(item, t.slot) : ''
    $('tupleHint').hidden = !note
    put('tupleHint', note)
    $('deltaLabel').hidden = !goal
    rows = goal ? [...item.frames[0].rows, ...item.frames[1].rows] : item.frames[0].rows

    const binding = t.slot || t.kind === 'control'

    onChange({ position, mode, target })
    graph.render({ rows, current, bound, other, mode, pin: focus, binding, recipe: item.source.recipe, goal })
  }
  return {
    display,
    handleKey,
    stop,
    dispose() {
      stop()
      graph.dispose()
    },
  }
}
