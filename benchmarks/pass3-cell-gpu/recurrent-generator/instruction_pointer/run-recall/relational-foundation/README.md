# Relational Cell pretraining

The model generates a complete named Cell with a template pointer followed by one conditional port pointer per required parent. Learned Recipe graph messages encode instructions, guard operands, shared slots, tables and Higher step wiring. Owner, port, field, parent and individual receipt rows are encoded from public native observations. Only published typed ports enter a pointer's address space. A receipt can inform the query without supplying a parent address. Static operand wiring tells the model which field roles may interact. The model scores those roles across the typed port domain. Dirty and watermark enter the template embedding as numeric features. The CPU does not test field equality, search for partners, apply a guard, or exclude an inactive rule.

Each reader has four attention heads and a four-times-width FFN. Memory, fields, projections, queries, residuals and FFNs widen together. All parameters are optimized. The graph encoder has two rounds of local message propagation. This limits how much distant internal Higher structure reaches a root. Native field inputs are the published field identities. Arbitrary arithmetic on the original values and recovery of unexposed state are unproven.

## Splits and data scale

The locked base corpus contains 9,536 training states and 540,407 verified **named** targets (143 multi-step Higher). Validation uses all 308 locked states. The binding test uses 114 states from three wiring families absent from training. Independent EggCC inputs shared-polynomial and crossed-difference share the same optimization rules. They test new programs within a family. Integer-abstracted catalog fingerprints are disjoint across splits. Of 174 validation target-template fingerprints, 42 also occur in training. Under this normalization the three binding-test templates have zero overlap. Stage and family results must be read separately.

The training archive has 699 integer-abstracted catalogs, 2,750 program fingerprints, 6,786 states with request history, and 414 states with a retirement in the current publication. 2,672 states have a target of arity three or more. Per-state semantic effect identities are recorded for only a small part of the base corpus. Physical aliases can share an effect. The number of verified distinct effects cannot be recovered from named counts alone.

The prefix extension replays 383 training tapes across 328 already-admitted programs. Each credited singleton has its own real pre-Submit boundary. All receipts, publication frames, terminal graphs and signed origins must agree with the archived native execution. 100,956 distinct prefix states have positive labels. The 100,000-state extension samples deterministically after excluding base overlap and held programs. It stores frames and receipt histories once per tape and materializes only the prefix available to the decision. These are additional states on known computation paths. They do not represent 100,956 freshly discovered effects or 100,956 new programs.

## Objectives, budgets and evaluation

Each update draws distinct states and at most 32 complete targets from each. CE is the mean within each state, followed by the mean over states. The entropy companion is the mean log number of verified named targets for the full sampled states. The resulting CE minus entropy uses the uniform known-target distribution. Unknown proofs are unlabeled. The set arm maximizes the expected recall of individually verified names over 16 independent draws, using the same sampling and architecture. Equivalent names can still inflate this surrogate relative to semantic coverage.

The per-model budget is 500,000 complete targets. Default AdamW LR is 0.001 with weight decay 0.01 and global norm clip 1. The live journal reports the unclipped norm and cumulative fraction of optimizer updates clipped. A sample every ~1,000 exposures is a single batch. Full validation runs at each 100K threshold. Every 10K threshold saves the actual updated weights and submits a native loopfact check at paid cap 256 for seeds 193 and 307. Fixed-schedule final tests use 16/32/64/128/256 paid caps and a full-schedule arm. Compare actual paid counts and graph/fact sets. Concurrent EPS is a workload measurement and may shift with host load.

Factorized random uses independent template/port draws on the constructible domains. The historical high-recall Stream iterates scheduled rules and uses host watermark-based anchors in discrete_reference.py. Its native results quantify that mixed search system. They cannot establish this Transformer's autonomous search ability.

## Reproduction

From the instruction_pointer directory, set PYTHON, CELL_DATA, CELL_COMPILER, CELL_REPLAY and PARTNER_INDEX_OUT to the verified interpreter, native executable and external data locations. The reproduction wrapper verifies both external mounts. Experiments write to the external volume and the project SwanLab watcher imports the live journals. The first command below creates the corpus once from the verified archives. An existing locked corpus is deliberately protected against overwriting.

```sh
sh partner_index_reproduce.sh relational_corpus.py prepare
sh partner_index_reproduce.sh relational_inventory.py evaluate
RC_PREFIX_STATES=100000 sh partner_index_reproduce.sh relational_prefixes.py prepare
sh partner_index_reproduce.sh relational_prefix_data.py prepare
sh partner_index_reproduce.sh relational_controls.py evaluate

RC_WIDTH=64 RC_DEPTH=2 RC_BATCH=16 RC_SEED=71 sh partner_index_reproduce.sh relational_train.py train
RC_WIDTH=64 RC_DEPTH=2 RC_BATCH=16 RC_SEED=113 sh partner_index_reproduce.sh relational_train.py train
RC_STATES=768 sh partner_index_reproduce.sh relational_train.py train
RC_EXTRA_STATES=100000 sh partner_index_reproduce.sh relational_train.py train
RC_OBJECTIVE=set sh partner_index_reproduce.sh relational_train.py train
RC_BATCH=64 RC_THREADS=2 sh partner_index_reproduce.sh relational_train.py train
RC_BATCH=256 RC_THREADS=4 sh partner_index_reproduce.sh relational_train.py train
RC_WIDTH=216 RC_DEPTH=2 RC_BATCH=256 RC_MICROBATCH=32 RC_THREADS=4 sh partner_index_reproduce.sh relational_train.py train
RC_WIDTH=128 RC_DEPTH=3 sh partner_index_reproduce.sh relational_train.py train
RC_WIDTH=256 RC_DEPTH=4 RC_THREADS=2 sh partner_index_reproduce.sh relational_train.py train
RC_WIDTH=512 RC_DEPTH=4 RC_THREADS=3 sh partner_index_reproduce.sh relational_train.py train

RC_PROBE_CHECKPOINT="$PARTNER_INDEX_OUT/continuation-exposure/relcell-d64-l2-ce-b16-s71-nall-t500000/weights-300064.pt" \
  sh partner_index_reproduce.sh relational_batch_probe.py evaluate
sh partner_index_reproduce.sh relational_report.py evaluate
sh partner_index_reproduce.sh relational_batch_compare.py evaluate
RC_COMPARE=width sh partner_index_reproduce.sh relational_batch_compare.py evaluate
PYTHONDONTWRITEBYTECODE=1 "$PYTHON" -m unittest -v test_relational_foundation
```

Per-run weights, resume state, full validation strata, native final facts, receipts, wall time and raw learning curves are in continuation-exposure/relcell-*. The relational-foundation directory contains split.json, semantic-inventory.json, prefix-inventory.json, batch-probe.json, baseline-native.sqlite, both baseline JSON files, and generated CSV summaries. Use the saved config/source hashes for exact continuation. Code snapshots e92c51ee and 0cf92585 preserve the initial implementation and prefix-enabled trainer used in launched runs. Each graph and native trial is measured at its actual exposure. Cohort comparisons require checking maturity, source and state distribution.
