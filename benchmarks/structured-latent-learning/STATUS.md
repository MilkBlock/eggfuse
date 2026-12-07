# Observed stops and retained learning state

The shared external SSD disconnected during the fourth Foundation run. After remounting the real APFS image, the shared MLflow SQLite database failed a read-only integrity check with `database disk image is malformed`. Tracking-dependent training is stopped. No historical database was overwritten. PNGs and per-run JSONL ledgers remain available in [the study directory](</Volumes/EggFuseWorkspace/structured-latent-learning-v1>). Local MLflow links in the historical run index require the tracking service to be healthy again.

|Foundation arm|Cumulative Cell exposures in the journal|Latest checkpoint exposures|Last checkpoint update|Stop|
|---|---:|---:|---:|---|
|Hash128|500,002|500,002|19,500|Fixed budget reached|
|Ordered128|500,002|500,002|19,500|Fixed budget reached|
|Hash256|500,002|500,002|19,500|Fixed budget reached|
|Ordered256|302,481|301,890|11,776|Volume interrupted|

The ZIP member CRCs for all four latest checkpoints and their latest milestones passed after remount. Cursor and exposure were read from the Ordered256 checkpoint metadata. Post-disconnection optimizer restoration and equal-wall final inference were not exercised. The 23 additional journaled updates beyond the last checkpoint are not a recoverable model. Equal-budget four-way final results remain incomplete.

On the 108-case independent program panel, Hash128, Ordered128 and Hash256 completed 4, 2 and 2 of 72 positive tasks and obtained 12, 6 and 8 Native effective operations. A single seed and common corpus limit the scope of this comparison. Search from the 500K Hash128 donor produced 12 verified original-task traces improving net return relative to their own complete unassisted parent. Against the original CE demonstrations there were zero strictly better traces and one equal-value distinct execution. The 32K multi-target CE study had 193 two-target contexts, with one sourced from the search archive. All four 64-update objectives tied on the independent panel.

Both long RLOO branches stopped on policy replay validation. The net-return arm rejected batch 336, and the distinct-reference-goal arm rejected batch 114. The maximum log-probability discrepancies were 0.00004077 and 0.00003338, exceeding the prespecified 0.00003. Independent diagnosis reproduced the Native receipts and signed tapes. Last persisted optimizer updates were 320 and 64 respectively. At equal update 64 both achieved 10/138 covered targets and 11,093 net ticks on the independent panel. Neither stop establishes learning saturation.

[Training curves](</Volumes/EggFuseWorkspace/structured-latent-learning-v1/foundation-curves.png>) · [RLOO curves](</Volumes/EggFuseWorkspace/structured-latent-learning-v1/post-foundation-rl.png>) · [Per-run links and raw ledgers](</Volumes/EggFuseWorkspace/structured-latent-learning-v1/RUNS.md>) · [Measured results through interruption](</Volumes/EggFuseWorkspace/structured-latent-learning-v1/RESULTS.md>)
