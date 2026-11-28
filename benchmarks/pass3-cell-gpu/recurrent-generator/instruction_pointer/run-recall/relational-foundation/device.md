# M3 Max training-step measurements

The width-216, depth-two model has 1,594,297 end-to-end parameters. The width-64 reference has 200,001. Both use four attention heads, two reader layers and FFN width 4d. The larger run uses eight physical microbatches of 32 distinct states per 256-state AdamW update. CE is averaged over states. Clipping and AdamW execute once per optimizer batch. The CPU regression checks ragged minibatches, gradient accumulation, a clipped update and complete Token probabilities. Key bias is softmax shift-invariant; FP32 cancellation in that direction can affect Adam's raw bias update without changing predictions.

A separate isolated benchmark on PyTorch 2.15.0 used FP32, four CPU threads and the built-in MPS backend with CPU fallback disabled. Models started from identical weights. Signed public field identities were unpacked on the host. The probe timed the original complete Token teacher-forced forward, backward, gradient clipping, AdamW step and an end-of-step device synchronization. The experiment changed no production model weights. Runtime execution and checkpoint validation were outside the benchmark. The probe reinitialized AdamW for each measured batch. Production training retains moments.

| Test | CPU wall seconds | Metal wall seconds |
|---|---:|---:|
| Same 32 states, 554 targets, warm median (4 timed steps per device) | 4.37 | 1.10 |
| First use of those shapes | 4.38 | 14.42 |
| Fresh 256 states, 4,242 targets | 36.84 | 52.35 |
| Fresh 256 states, 3,873 targets | 34.38 | 42.05 |
| Fresh 256 states, 3,649 targets | 41.02 | 43.27 |

The three fresh batches used eight 32-state microbatches each, with different programs, port counts, histories and arities. New static graph transfer and host batch preparation are included. CPU and GPU CE agreed within 0.000002 on the fixed batch. Relative clipped-gradient errors were below 0.000007 on both tests.

**Timing limitation.** macOS emitted 5,059 insufficient-space warnings from MPSGraph during the fresh-batch trial. This occurred on the internal Darwin temporary volume despite the project TMPDIR and experiment artifacts being on the external disk. The two finished probe processes left 2,311 empty temporary directories, which were removed. The fresh-batch timings cannot estimate clean-disk Metal throughput or establish that shape changes alone caused the observed overhead. CPU training and data collection were running concurrently. The fixed-shape run demonstrates achievable warm-step performance. Sustained acceleration of the real mixed-shape workload remains unverified.

For reproduction, ensure the internal macOS temporary volume and external experiment volumes have adequate space. From instruction_pointer use:

```sh
PYTORCH_ENABLE_MPS_FALLBACK=0 RC_WIDTH=216 RC_PROBE_STATES=32 sh partner_index_reproduce.sh relational_device_probe.py cost
PYTORCH_ENABLE_MPS_FALLBACK=0 RC_WIDTH=216 RC_FRESH_BATCHES=3 sh partner_index_reproduce.sh relational_device_probe.py cost
```

The online policies, native accounting and 500K scaling experiments continue to use CPU. The GPU measurements concern training on known prefixes only.
