// Owns the SVG viewport and the lifetime of its layout worker. Never reads sample data directly.
// Regions are nested, from the current/pinned ports to all highlighted neighbours.
export function graphViewport(width, height, image, regions = []) {
  const usable = Math.max(1, height - 46) // Keep highlighted ports above the floating controls.
  const fit = (box) => Math.min(Math.max(1, width - 28) / box.width, Math.max(1, usable - 22) / box.height)
  const full = Math.min(1.48, fit(image))
  // A DOT label is 13 units tall. Keep the entire diagram when it already
  // reads at ~12 px. Otherwise prefer the widest readable group of highlights.
  const subject = full < 0.92 && (regions.findLast((box) => fit(box) >= 0.92) ?? regions[0])
  const scale = subject ? Math.max(full, Math.min(1, fit(subject))) : full
  function offset(space, length, margin, center) {
    const spare = space - length * scale
    if (!subject || spare >= 2 * margin) return spare / 2
    return Math.max(spare - margin, Math.min(margin, space / 2 - center * scale))
  }
  return {
    scale,
    x: offset(width, image.width, 14, subject && subject.x + subject.width / 2),
    y: offset(usable, image.height, 11, subject && subject.y + subject.height / 2),
  }
}

function focusRegions(svg) {
  // Read the mounted coordinates once. Graphviz translates the graph group
  // inside the SVG; a node's local getBBox() omits this translation.
  const frame = svg.getBoundingClientRect()
  if (!frame.width || !frame.height) return []
  const sx = svg.viewBox.baseVal.width / frame.width
  const sy = svg.viewBox.baseVal.height / frame.height
  const regions = []
  for (const port of svg.querySelectorAll('g.node[id^="port-"]')) {
    const classes = port.classList
    let level
    if (classes.contains('selected') || classes.contains('port-now')) level = 0
    else if (classes.contains('port-bound')) level = 1
    else if (classes.contains('port-other') || classes.contains('port-goal')) level = 2
    else continue
    const rect = port.getBoundingClientRect()
    if (!rect.width || !rect.height) continue
    for (let i = level; i < 3; i++) {
      const prev = regions[i] ?? rect
      regions[i] = {
        left: Math.min(rect.left, prev.left),
        top: Math.min(rect.top, prev.top),
        right: Math.max(rect.right, prev.right),
        bottom: Math.max(rect.bottom, prev.bottom),
      }
    }
  }
  return regions.filter(Boolean).map((r) => ({
    x: (r.left - frame.left) * sx,
    y: (r.top - frame.top) * sy,
    width: (r.right - r.left) * sx,
    height: (r.bottom - r.top) * sy,
  }))
}

export function mountGraph(root, { pinpoint, onError }) {
  const $ = (id) => root.querySelector('#' + id)
  const put = (id, v) => {
    $(id).textContent = v
  }
  let generation = 0,
    worker,
    timeout = 0,
    rows = [],
    svg = null,
    regions = [],
    scale = 1,
    x = 0,
    y = 0,
    drag,
    mode,
    focus
  function transform() {
    if (svg) svg.style.transform = 'translate(' + x + 'px,' + y + 'px) scale(' + scale + ')'
  }
  const panel = $('drawing')
  function fit() {
    if (!svg) return
    const view = graphViewport(panel.clientWidth, panel.clientHeight, svg.viewBox.baseVal, regions)
    scale = view.scale
    x = view.x
    y = view.y
    transform()
  }
  function zoom(f, cx = panel.clientWidth / 2, cy = panel.clientHeight / 2) {
    if (!svg) return
    const next = Math.max(0.008, Math.min(7, scale * f))
    x = cx - ((cx - x) * next) / scale
    y = cy - ((cy - y) * next) / scale
    scale = next
    transform()
  }
  $('up').onclick = () => zoom(1.35)
  $('down').onclick = () => zoom(1 / 1.35)
  $('fit').onclick = () => {
    regions = []
    fit()
  }
  panel.onwheel = (e) => {
    if (!document.fullscreenElement && !e.ctrlKey && !e.metaKey) return
    e.preventDefault()
    const rect = panel.getBoundingClientRect()
    zoom(Math.exp(-e.deltaY * 0.002), e.clientX - rect.left, e.clientY - rect.top)
  }
  panel.onpointerdown = (e) => {
    if (e.button !== 0) return
    drag = { px: e.clientX, py: e.clientY, x, y, target: e.target.closest('g.node') }
    panel.setPointerCapture(e.pointerId)
    panel.classList.add('moving')
  }
  panel.onpointermove = (e) => {
    if (!drag) return
    x = drag.x + e.clientX - drag.px
    y = drag.y + e.clientY - drag.py
    transform()
  }
  panel.onpointerup = (e) => {
    panel.classList.remove('moving')
    const last = drag
    drag = null
    if (last?.target?.id?.startsWith('port-') && Math.hypot(e.clientX - last.px, e.clientY - last.py) < 5) {
      const row = rows[Number(last.target.id.split('-')[1])]
      if (row) pinpoint(row.id)
    }
  }
  panel.onpointercancel = () => {
    drag = null
    panel.classList.remove('moving')
  }
  const resize = new ResizeObserver(fit)
  resize.observe(panel)
  $('expand').onclick = async () => {
    try {
      if (document.fullscreenElement) await document.exitFullscreen()
      else await $('canvas').requestFullscreen()
    } catch {
      put('message', '当前浏览器不支持全屏，请使用缩放工具。')
    }
  }

  function failed(msg) {
    clearTimeout(timeout)
    timeout = 0
    worker?.terminate()
    worker = null
    onError()
    put('message', msg)
    svg = null
    panel.replaceChildren()
  }
  function mounted({ data }) {
    if (data.seq !== generation) return
    clearTimeout(timeout)
    timeout = 0
    if (data.error) {
      failed('图布局失败。请切回自动聚焦。')
      return
    }
    const root = new DOMParser().parseFromString(data.svg, 'image/svg+xml').documentElement
    if (root.localName !== 'svg') {
      failed('没有收到有效的 E-graph 图。')
      return
    }
    svg = document.importNode(root, true)
    const size = svg.viewBox.baseVal
    svg.setAttribute('width', size.width)
    svg.setAttribute('height', size.height)
    svg.setAttribute('aria-label', '公开端口与等价类')
    for (const n of svg.querySelectorAll('g.node[id^="port-"]')) {
      const r = rows[Number(n.id.slice(5))]
      if (!r) continue
      if (r.id === focus) n.classList.add('selected')
      n.setAttribute('tabindex', '0')
      n.setAttribute('role', 'button')
      n.setAttribute('aria-label', r.label + ' ' + r.id)
      n.onkeydown = (e) => {
        if (e.key === 'Enter') {
          e.preventDefault()
          pinpoint(r.id)
        }
      }
    }
    panel.replaceChildren(svg)
    regions = mode === 'focus' ? focusRegions(svg) : []
    fit()
    put('message', '')
    put(
      'hidden',
      mode === 'all'
        ? '已展示全部 ' + data.total + ' 项  ·  收起'
        : '显示 ' + data.shown + ' / ' + data.total + '  ·  隐藏 ' + (data.total - data.shown) + ' 项',
    )
    if (data.otherShown < data.otherTotal) {
      put(
        'forkhint',
        '图中可见 ' +
          data.otherShown +
          ' / ' +
          data.otherTotal +
          ' 个其他分支。点选列表中任一地址查看对应样本。',
      )
    }
    put(
      'frame',
      (data.goalTotal ? '起点 + Δ ' + data.goalShown + '/' + data.goalTotal : '公开起点') +
        '  ·  ' +
        data.classes +
        ' 个可见等价类',
    )
  }

  function render(model) {
    rows = model.rows
    mode = model.mode
    focus = model.pin
    $('deltaLabel').hidden = !model.goal
    if (timeout) {
      worker.terminate()
      worker = null
    }
    clearTimeout(timeout)
    if (!worker) {
      worker = new Worker(new URL('./graph.js', import.meta.url), { type: 'module' })
      worker.onmessage = mounted
      worker.onerror = () => failed('Graphviz 载入失败。请检查 AideDoc 本机资源。')
    }
    svg = null
    panel.replaceChildren()
    put('message', '正在布局 ' + (mode === 'all' ? rows.length + ' 项' : '当前邻域') + '…')
    put('hidden', '计算中…')
    put('frame', '')
    const landscape = mode === 'focus' && panel.clientWidth > 1.3 * panel.clientHeight
    worker.postMessage({ ...model, landscape, seq: ++generation })
    timeout = setTimeout(() => failed('布局超时。请切回自动聚焦。'), 18000)
  }
  function dispose() {
    clearTimeout(timeout)
    worker?.terminate()
    resize.disconnect()
  }
  return { render, busy: () => !!timeout, dispose }
}
