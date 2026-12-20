// AideDoc renders Scalar descriptions lazily, and can replace them on revision changes.
// Bind only explicit sample links. Keep playback outside Scalar's hash router.
const reference = document.getElementById('reference')
const initial = new URL(location.href).searchParams
const selector = 'a[href*="dataset="]'
let restored = false
let assets
let inventory
function readIndex() {
  inventory ??= readJSON('datasets').catch((error) => {
    inventory = null
    throw error
  })
  return inventory
}
async function readJSON(resource) {
  const response = await fetch(new URL(resource, import.meta.url), { cache: 'no-store' })
  if (!response.ok) throw Error('本机证据暂不可读')
  return response.json()
}

const tables = new WeakSet()
const panels = new Map([
  ['inventory', async () => (await import('./inventory.mjs')).mountInventory],
  ['third-pairs', async () => (await import('./third-pairs.mjs')).mountThirdPairs],
  ['prior-pairs', async () => (await import('./prior-pairs.mjs')).mountPriorPairs],
  [
    'quality',
    async () => {
      const [{ mountQuality }, catalog] = await Promise.all([import('./quality.mjs'), readJSON('evidence')])
      return (table, index, draw) => mountQuality(table, catalog, index, draw)
    },
  ],
])

function enhance(table, panel) {
  if (!panels.has(panel)) return
  if (tables.has(table)) return
  tables.add(table)
  Promise.all([panels.get(panel)(), readIndex()])
    .then(([mount, index]) => {
      if (!table.isConnected) return
      const draw = (trigger, mode, inherit) => {
        const q = new URL(trigger.href).searchParams
        q.set('mode', mode)
        if (inherit) q.set('inherit', '1')
        openReplay(trigger, q, true)
      }
      mount(table, index, draw)
    })
    .catch((error) => {
      tables.delete(table)
      console.warn('ABI evidence', error)
    })
}

async function resources() {
  const [template, css, counts, viewer] = await Promise.all([
    fetch(new URL('replay.html', import.meta.url)),
    fetch(new URL('explorer.css', import.meta.url)),
    readIndex(),
    import('./explorer.js'),
  ])
  if (!template.ok || !css.ok) throw Error('回放资源不可用')
  const content = document.createElement('template')
  // The component markup comes from a fixed bundled asset, never from an ABI record.
  content.innerHTML = await template.text()
  const styles = document.createElement('style')
  styles.textContent = await css.text()
  content.content.prepend(styles)
  return { content, meta: counts, mount: viewer.mountReplay }
}

class SampleReplay extends HTMLElement {
  connectedCallback() {
    if (!this.shadowRoot) this.attachShadow({ mode: 'open' })
    this.shadowRoot.textContent = '正在读取本机样本…'
    const theme = () => this.toggleAttribute('dark', document.body.classList.contains('dark-mode'))
    this.themeObserver = new MutationObserver(theme)
    this.themeObserver.observe(document.body, { attributes: true, attributeFilter: ['class'] })
    theme()
    const attempt = Symbol()
    this.attempt = attempt
    ;(assets ??= resources())
      .then(({ content, meta, mount }) => {
        if (this.attempt !== attempt) return
        this.shadowRoot.replaceChildren(content.content.cloneNode(true))
        this.viewer = mount(this.shadowRoot, this.params, meta, this.close)
      })
      .catch((error) => {
        console.error('ABI sample viewer', error)
        if (this.attempt !== attempt) return
        assets = null
        const dismiss = document.createElement('button')
        dismiss.textContent = '收起'
        dismiss.onclick = this.close
        this.shadowRoot.replaceChildren('本机样本暂时不可用。', dismiss)
      })
  }
  disconnectedCallback() {
    this.themeObserver?.disconnect()
    this.attempt = null
    this.viewer?.dispose()
    this.viewer = null
  }
}
customElements.define('egg-sample-replay', SampleReplay)

function openReplay(trigger, params, deepLink = false) {
  const row = trigger.closest('tr')
  const anchor = row || trigger.closest('p') || trigger
  const old = anchor.nextElementSibling
  if (old?.classList.contains('egg-replay-slot')) {
    const collapse = trigger.getAttribute('aria-expanded') === 'true'
    old.querySelector('egg-sample-replay')?.close()
    if (collapse && !deepLink) return
  }
  const slot = document.createElement(row ? 'tr' : 'div')
  slot.className = 'egg-replay-slot'
  const target = row ? slot.insertCell() : slot
  if (row) target.colSpan = row.cells.length
  const player = document.createElement('egg-sample-replay')
  player.params = params
  player.setAttribute('role', 'region')
  player.setAttribute('aria-label', params.get('dataset') + ' 样本回放')
  player.close = () => {
    trigger.setAttribute('aria-expanded', 'false')
    slot.remove()
    trigger.focus({ preventScroll: true })
  }
  trigger.setAttribute('aria-expanded', 'true')
  target.append(player)
  anchor.after(slot)
  requestAnimationFrame(() => {
    if (!anchor.isConnected) return
    const { top, bottom } = anchor.getBoundingClientRect()
    const bar = document.getElementById('version-bar')?.getBoundingClientRect().bottom || 100
    if (deepLink || top < bar || bottom > innerHeight * 0.44) {
      anchor.style.scrollMarginTop = bar + 8 + 'px'
      anchor.scrollIntoView({ block: 'start' })
    }
  })
}

function bind(link) {
  if (link.hasAttribute('data-egg-dataset')) return
  const url = new URL(link.href)
  const params = url.searchParams
  const ds = params.get('dataset')
  // Historical contracts remain immutable. Their obsolete links are also handled inline.
  const archived = url.origin === 'http://127.0.0.1:8736' && url.pathname === '/abi-docs/samples'
  const native =
    url.origin === location.origin &&
    url.pathname === '/reference' &&
    params.get('page') === 'dataset-quality'
  if (!(native || archived) || !ds) return
  if (archived) {
    url.host = location.host
    url.pathname = '/reference'
    params.set('page', 'dataset-quality')
    params.set('review', 'off')
    link.href = url.href
  }
  const row = link.closest('tr')
  const main = row && row.cells[0]?.textContent.trim() === ds && !params.has('mode')
  link.dataset.eggDataset = ds
  link.removeAttribute('target')
  link.setAttribute('role', 'button')
  link.setAttribute('aria-expanded', 'false')
  if (row) {
    row.closest('table').classList.add('egg-sample-table')
    row.closest('.introduction-section')?.classList.add('egg-has-samples')
    row.classList.add('egg-sample-source')
  }
  if (main) {
    link.classList.add('egg-draw')
    enhance(row.closest('table'), params.get('panel'))
    link.setAttribute('aria-label', ds + ' 随机抽样 · ' + link.textContent)
  }
  link.addEventListener('click', (event) => {
    event.preventDefault()
    event.stopPropagation()
    openReplay(link, params)
  })
  link.addEventListener('keydown', (event) => {
    if (event.code === 'Space') {
      event.preventDefault()
      link.click()
    }
  })
  if (main && !restored && initial.get('dataset') === ds) {
    restored = true
    openReplay(link, initial, true)
  }
}

function enhanceCube(table) {
  if (tables.has(table) || table.rows?.[0]?.cells[0]?.textContent.trim() !== 'R518 · P1') return
  tables.add(table)
  import('./native-grid.mjs').then(({ mountCube }) => {
    if (table.isConnected) mountCube(table)
  }).catch(() => tables.delete(table))
}

function scan(node) {
  if (node.nodeType !== Node.ELEMENT_NODE) return
  if (node.matches('table')) enhanceCube(node)
  node.querySelectorAll('table').forEach(enhanceCube)
  if (node.matches(selector)) bind(node)
  node.querySelectorAll(selector).forEach(bind)
}
if (reference) {
  scan(reference)
  new MutationObserver((records) => {
    for (const record of records) for (const node of record.addedNodes) scan(node)
  }).observe(reference, { childList: true, subtree: true })
}
