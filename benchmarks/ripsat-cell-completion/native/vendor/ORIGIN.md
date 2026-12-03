The two library sources are exported from MilkBlock/eggfuse commit
`505a8a8f6f3d4aff43826daca773fe100f2c0b78` at
`engine/cell-runtime` and `engine/structural-key`. The extension uses the
same named replay and EPT feature set as the packaged command-line worker.
The local Cargo manifest omits the research-only examples and the embedded
variant adds a per-executor `export_token_memory_with_fields` option for the
same field observation as `EGGFUSE_REPLAY_FIELD_VALUES=1`. It leaves the
Python process environment intact. Execution, validation and EPT accounting use the
original implementation. Build the standalone reference worker against the
pinned unmodified checkout to compare the paths independently.

The pinned repository has no license file at its root or inside these two
library directories. The upstream `egglog/LICENSE` and `workloads/pass3/LICENSE.eggcc`
apply to separate source trees outside this export. Cargo's third-party
dependencies retain their own license declarations in their published crates.
