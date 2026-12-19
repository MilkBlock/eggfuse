// Keep Graphviz/WASM off the UI thread. Layout is independently testable in Node.
import { instance } from '../assets/reference/viz-X7LMNPNL.js'
import { layout } from './graph-layout.mjs'

const viz = instance()
self.onmessage = async ({ data }) => {
  try {
    const { dot, ...counts } = layout(data)
    const svg = (await viz).renderString(dot, { format: 'svg', engine: 'dot' })
    self.postMessage({ svg, ...counts, seq: data.seq })
  } catch (error) {
    self.postMessage({ error: String(error), seq: data.seq })
  }
}
