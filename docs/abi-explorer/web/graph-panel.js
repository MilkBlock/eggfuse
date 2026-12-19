// Owns the SVG viewport and the lifetime of its layout worker. Never reads sample data directly.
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
    const { width: w, height: h } = svg.viewBox.baseVal
    const W = panel.clientWidth,
      H = panel.clientHeight - 46
    scale = Math.min(1.48, (W - 28) / w, (H - 22) / h)
    x = (W - w * scale) / 2
    y = (H - h * scale) / 2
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
  $('fit').onclick = fit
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
    worker.postMessage({ ...model, seq: ++generation })
    timeout = setTimeout(() => failed('布局超时。请切回自动聚焦。'), 18000)
  }
  function dispose() {
    clearTimeout(timeout)
    worker?.terminate()
    resize.disconnect()
  }
  return { render, busy: () => !!timeout, dispose }
}
