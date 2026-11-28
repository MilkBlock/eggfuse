# Purified Math native completion corpus

The unit of the 1M quota is one **complete signed Teacher request with a positive native effective-op origin** in the training partition. A request with three effective operations counts once. The full tape includes admitted zero-gain requests and their effects on the subsequent public state. Split sizes, shard checksums and the exact counts come from the completed corpus. No model, training exposures or neural execution scores are involved.

## Sources and execution

1. Split the seven ground expressions of the original MathMicrobenchmark by source before sampling. The released donor JSON files are real egglog graphs after eight source iterations per expression. These bounded full-Math runs provide local structures. Their endpoints never serve as purified closure labels.
2. Select connected native rows around shared e-classes. Expose typed RipenInput slots for missing children, preserve aliasing and known local equalities, require finite ground representatives, and count all visible Math e-nodes including the boundary nodes. The sample specifies the whole local graph with no distinguished root. Reject slices exceeding 20 input nodes.
3. Reuse the compiled purified prelude and supply the extracted initial rows to a new native Executor per entry. Exact capture runs to a no-change iteration. A fresh Executor replays the complete signed tape with matching named parents, admission counts, native final state, run changes and EPT ledger. Store public run frames and the full request tape.
4. Execute the standalone self-contained purified `.egg` in egglog. Verify its no-change report and the complete typed closure. A separate interface audit re-executes each entry and compares **both** initial and final graphs with the concrete boundary identities fixed. The outer push/pop in the audit isolates programs in reused CLI processes.
5. Deduplicate inputs and outputs using BLISS canonical labellings of the full directed graph with ordered operand vertices, separate Math e-classes and boundary identities, and exact literal labels. The database compares canonical bytes, including sorted colour meanings. The breadth metrics permit consistent boundary renaming. A single input or output structure occurs in only one split. Each source expression also occurs in only one split; all seven come from the same original benchmark.

A named causal chain is counted when the actual published versions and producer references account for its prerequisites. Zero-step closures have depth 0. The current extractor withholds depth for ambiguous existing-class merges, forwarded ports and replacement versions. The report gives the denominator, depth histogram and observed productive requests after the first run. Native Run count includes a terminal no-change check and is reported independently.

## Reproduce

Use Python 3.12 with `igraph==1.0.0`, Rust, the egglog CLI, and the experiment branch of the native CCP runtime. The release records the native checkout, binary, rule prelude, donor graph and compiled program fingerprints in `provenance.json`. Byte-identical sampling uses the saved donor exports, compiled IR and producer settings. For a new census use an empty output directory. Put temporary files and build products on external APFS, bulk shards on the external SSD.

From this directory, with `NATIVE` pointing to the native checkout, `BUILD` to an external build folder, `OUT` to the corpus, and `TMPDIR` and `SQLITE_TMPDIR` to external scratch:

```sh
python prepare_corpus_worker.py "$NATIVE" "$BUILD" "$CELL_COMPILER"
python math_donors.py ../../egglog/tests/math-microbenchmark.egg "$OUT/donors"
mkdir -p "$OUT/recipe"
cp math-20-purified-v1.egg "$BUILD/ir/program.json" "$OUT/recipe/"
python generate_purified.py --out "$OUT" --scratch "$TMPDIR" \
  --worker "$BUILD/target/release/ripsat-corpus-worker" \
  --program "$BUILD/ir/program.json" --jobs 10 --attempts 32 --holdout 128 --target 1000000
python summarize_purified.py "$OUT" --jobs 6
python check_corpus_interfaces.py "$OUT" "$TMPDIR" --jobs 4
python corpus_reader.py "$OUT" --split train
python corpus_reader.py "$OUT" --split test --egg > "$TMPDIR/heldout-example.egg"
```

## Read the data

The release consists of gzip JSONL shards, the SQLite index, the common program IR, the purified prelude and the source donors. Each sample stores its entry commands, initial and terminal native rows, frame deltas, accepted prefix information, complete named requests and per-origin effective credit. Concatenating the prelude before `;; Local input`, the sample's `entry`, and `(run-schedule (saturate (run)))` reconstructs its self-contained program. The canonical IDs, source selection and future outcomes are offline metadata.

```python
from pathlib import Path
from corpus_reader import worlds, completions

for world in worlds(Path(corpus_directory).resolve(), "train"):
    for observed_state, (rule, named_parent_refs) in completions(world):
        # observed_state contains current public ports, epoch, run and prior issued prefix.
        # The target includes every required parent (token, operation, version).
        ...
```

Use `completions(world, positive_only=False)` for the complete native execution order, including accepted intermediate and zero-gain requests. The positive-only view conditions on the actual history, including preceding zero-gain requests. The native replay certificate applies to the complete tape.

`shards.sha256.json` records the exact delivered bytes. The read-back audit checks every gzip member against the indexed offset and canonical IDs and reconstructs the public prefix for every training label. `interface-replay.json` ties boundary-preserving independent native verification to the same shard digests. The training set can exceed its target by the positive requests in the last intact entry.
