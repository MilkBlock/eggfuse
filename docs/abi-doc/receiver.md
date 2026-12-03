# Native named execution

**Research source `505a8a8f` and packaged worker source `9d266eec`.** Both Rust workers construct `Executor::new(Graph::new(program)?, …)`. Named execution adds a source for requests, public frames and native receipts to the research runtime. The main CPU manifest at the documented revision lacks the worker's required Cargo features. Pin a compatible checkout and the executable used in an evaluation.

| Caller | Input and selection | Execution and evidence |
|---|---|---|
| EggCC EPT `reference` / `capture` | Compiled program; native engine discovers matches | Reference runs the schedule. Capture records the requests for teacher use |
| EggCC EPT `replay` / `online` | Program-bound tape or ordered online proposals | Verifies the supplied bindings and publishes their effects under the native schedule |
| Python RipSat `receiver()` | Starts `ripsat-window-worker PROGRAM FRAMES --propose`; one JSON packet per stdin line | Rust worker constructs a fresh executor for each packet, replays the supplied prefix and writes a JSON response |

### EPT replay

```sh
ept-receiver capture program.json tape.json time
ept-receiver replay program.json tape.json time --ept-origins
```

A regular tape carries `schema` (`cell-token-replay/v2`), SHA-256 of the exact compiled program bytes, `repair_events` and ordered `requests`. The seeded address profile has its own schema. A named Primitive request has a signed `token`, `run`, `rule` and ordered `parents`. One parent has wire shape `{"address":{"token":-5,"op":0},"version":0}`. The chosen program and current publication determine validity. A mismatched tape schema or program digest fails before replay. A rejected binding, a duplicate, an accepted request and newly effective work are separate observations.

### Python window worker

A proposal packet contains `initial`, `requests`, optionally `through` and offline `audit_next`. With `through`, Python checks the returned `committed_runs`. Rust returns counts, unused requests, final rows and credit. Premature schedule closure or unused requests beyond the requested boundary fail the bounded replay. The Python package compiles the worker against an explicitly selected Rust checkout. Its worker packet and the EggCC tape have different envelopes. In the packaged collection pipeline the separate egglog CLI checks graphs independently.

[Research receiver roles](https://github.com/MilkBlock/eggfuse/blob/505a8a8f6f3d4aff43826daca773fe100f2c0b78/engine/cell-runtime/examples/cell_token_replay.rs) · [Request structs](https://github.com/MilkBlock/eggfuse/blob/505a8a8f6f3d4aff43826daca773fe100f2c0b78/engine/cell-runtime/src/cell_tokens.rs) · [Python launcher and build features](https://github.com/MilkBlock/eggfuse/blob/9d266eec02ba490a20b9ce84648c65739ea39643/benchmarks/ripsat-cell-completion/eggfuse/ripsat/native.py) · [Window worker](https://github.com/MilkBlock/eggfuse/blob/9d266eec02ba490a20b9ce84648c65739ea39643/benchmarks/ripsat-cell-completion/eggfuse/ripsat/assets/corpus_worker.rs) · [Worker build revision](https://github.com/MilkBlock/eggfuse/blob/9d266eec02ba490a20b9ce84648c65739ea39643/benchmarks/ripsat-cell-completion/PACKAGE.md)

## Verified example

On the two-request fixture, Run 1 read initial Port (-3, 0, 0). Run 2 read Port (1, 1, 1) published by the first request. The archived EPT executable accepted both requests. Capture, reference and replay all exported state SHA-256 `55c97e6d9913c51e16d994ed7b0f2835a15e1489be333e3dbfd90d3fe9fed58a`. Replacing the tape program digest with zeros failed before execution. Program SHA-256 `82d9fa54d0ae8ed2447731adb68d62de2658d695621cf5c695b5a944a7369b6d`; binary SHA-256 `db0979463a1f3acd9f53da7001d4fe43c56d1ee4bcc7ce22ae3e319d3b716a67`. This checks the EPT roles on one program. A reproducible build tying that archived executable to the linked research revision remains unverified.

The two signed requests in that tape, in their original order:

```json
[
  {"token": 1, "run": 1, "rule": 1, "parents": [{"address": {"token": -3, "op": 0}, "version": 0}]},
  {"token": 2, "run": 2, "rule": 1, "parents": [{"address": {"token": 1, "op": 1}, "version": 1}]}
]
```
