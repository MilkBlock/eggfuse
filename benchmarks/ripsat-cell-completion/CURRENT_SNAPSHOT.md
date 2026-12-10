# Explicit application to a current snapshot

A named primitive request can set `current_snapshot: true`. The receiver checks the original ordered references, versions, bindings and primitive guards in its scheduled Run. The flag allows an otherwise clean occurrence and relaxes the semi-naive input-age test for this request. The normal publication and credit ledger record the result in the actual Run. Automatic search and legacy packets use the existing trigger semantics.

The audit used the FCD V2 reconstructed END panel and the archived earlier witnesses. For all 573 states, replay of the original tape reproduced archived counts, credit and final rows. Strict late submission failed 573 times with untriggered_rule. Opt-in late submission succeeded 573 times, each producing one credited operation and one extra final row. Changing the parent versions failed 573 times. The paired mixed-page control fit the available budget in 569 states and reproduced one strict rejection and one successful opt-in application. Independent executor replay reproduced each treatment receipt.

This is a Native receiver experiment using offline-selected bindings from four rules. It measures late execution on this selected panel. Autonomous discovery, teacher search coverage, student learning and multi-Run task completion remain unmeasured.

From this directory:

```sh
cargo build --release --offline --locked --manifest-path native/Cargo.toml --bin ripsat-named-worker
python3 audit_current_snapshot.py native/target/release/ripsat-named-worker "$FCD_V2_ROOT" receipts.jsonl.gz
```

## Autonomous four-region comparison

At 573 reconstructed END prefixes from 17 programs, independent enumeration of all 4,840 typed public bindings produced 0 individually productive strict calls and 2,185 individually productive snapshot calls. All 573 prefixes had at least one snapshot completion. Each candidate was tested against the same pending page in a separate Native fork.

The second trial used two round-16 width-512 students, 128 paired initial worlds per seed, and the original 16-Cell cap. The isolated cohort build opts all explicit primitive calls into current-snapshot validation. CE sampled 128 END prefixes per seed, supervising the first productive binding in deterministic enumeration order. Each student received 16 fresh AdamW steps at 1e-5 (268/273 supervised actions). Prefixes were reconstructed under strict semantics for pre-publication CE. No END was supervised. Evaluation started from normal initial states and used the trained policy throughout.

| Weights / verifier | Effective ops | Paid Cells | Regions reached | Nonempty fingerprints, seeds 71 / 113 | All regions |
|---|---:|---:|---:|---:|---:|
| Frozen / strict | 290 | 1535 | 110 | 18 / 17 | 0 |
| Frozen / current | 324 | 1568 | 112 | 21 / 18 | 0 |
| Short CE / strict | 298 | 1726 | 121 | 18 / 15 | 0 |
| Short CE / current | 347 | 1808 | 133 | 23 / 20 | 0 |

No trajectory crossed 90% reference-node coverage. Counts pool seeds on the same 128 worlds; the fingerprint counts are separate per seed. CE increases the amount of inference used. This trial does not compare CE against a matched amount of ASD training.

Run compare_snapshot_discovery.py on the FCD V2 states directory with the named worker. Apply current_snapshot_cohort.patch to a separate copy of the archived latent-throughput-v4/next/rebuild source, then build its release library with Cargo. Run snapshot_student_trial.py inside the historical CEM environment with the source checkpoint, rebuilt library, states directory, compressed discovery output, output JSON and seed. Use --evaluate-saved to include the strict post-CE control. track_snapshot_trial.py uses the MLflow environment. Per-world metrics and trained weights reside in /Volumes/CEMWidthDec09/scaling-dec10/current-snapshot/.

## Full terminal graph from the restored END frontier

The offline teacher obtained the reference fixed point from the original initial facts using the original saturate schedule. At each actual publication it mapped needed constructor derivations to currently visible ordered, versioned parents. The live receiver applied current-snapshot validation only to newly issued requests above the archived prefix token cutoff. Replaying END first reproduced the original counts, final graph, credit and reward. The teacher suffix was then independently replayed from the restored prefix, including requests, choices, publication history, immutable registry, final receipt and reward. No student learning was involved.

Across 573 reconstructed END states of 17 constructor programs, 426 reached the exact canonical reference graph (357 with explicit END, 69 on the last paid Cell). All 147 incomplete states exhausted the 16-Cell cap. Every tested primitive produces at most one constructor row. On each state the teacher produced exactly the smaller of the remaining missing rows and available paid Cells. This gives the maximum possible row coverage for the primitive-only continuation on this panel. Dynamic Higher creation was outside the teacher strategy. All 573 suffixes had positive net reward. Singletons and groundable constructor rows were checked before canonical comparison; this result does not cover arbitrary unions, functions, or nonmonotone programs.

The retained receipts are in /Volumes/CEMWidthDec09/scaling-dec10/current-snapshot/full-terminal.jsonl.gz. Build the isolated cohort library with current_snapshot_cohort.patch and run audit_terminal_completion.py with the states directory, absolute cohort library path, and output archive.
