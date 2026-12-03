# Browser RipSat

The live ABI page loads a dedicated module worker on demand. ONNX Runtime Web runs the frozen v3 policy using single-threaded WASM. The Rust named-request executor runs separately under WASI Preview 1, with in-memory files. No policy or execution HTTP endpoint is needed.

## Rebuild

Use the EggFuse Git checkout, the Harmonic v3 training sources, PyTorch, ONNX, Rust with wasm32-wasip1, and Node. From this directory run:

```sh
sh build-wasi.sh "$EGGFUSE_GIT" "$WASI_BUILD"
PYTHONPATH="$HARMONIC" python export_model.py "$CHECKPOINT" "$PROGRAM" "$EXPORT"
npm ci --ignore-scripts
python assemble.py "$EXPORT" "$WASI_BUILD/oracle/target/wasm32-wasip1/release/ripsat-window-worker.wasm" "$PROGRAM" "$NATIVE_CAPTURE" "$AIDEDOC_BUILD_DIR/assets/ripsat"
```

Set AIDEDOC_BUILD_DIR to the active AideDoc portal build before starting the service. Its static assets directory hosts the generated files. Reassemble there when replacing the portal build. The program is the packaged eight-rule calculus.json, and NATIVE_CAPTURE is the independent worker's verified capture for its exact initial graph. The selected checkpoint is page-verified-w96-s71-grounded/weights-500036.pt. export_model.py records the checkpoint SHA-256 and registered parameter count. The fixed catalogue's instruction vectors are computed once from the frozen encoder. Existing PyTorch history weights are unused under the shared empty draft policy.

## Limits

One greedy proposal and eleven seeded samples per public Run, exact page deduplication, at most eight Runs, two parents per Recipe, 32 visible ports and three fields per port. The demonstration rebuilds each bounded native prefix from the same initial graph. A step may yield zero effective operations or a rejection. The policy only sees public fields. A separate exact digest of the independent saturated export is checked after execution; it does not select actions or stop the rollout. The digest is specific to this fixture, row order and native exporter. The UI separates that result from END, schedule closure and budget exhaustion.

In Chromium, the fixed seed produced 5 → 10 → 11 public ports and 6 newly effective operations. The second committed Run matched the independent closure; the next decision returned END. The two publishing Runs issued three unique requests, two accepted and one rejected for type. verify_browser.py independently replays these requests and checks the counts and credits. verify_export.py compares the exported policy against eager PyTorch on the three public frames at a fixed prefix; the maximum observed finite logit difference was 0.00000668. These are fixture checks, not a held-out benchmark.
