# Resuming a native corpus under a new toolchain signature

The original collector can resume a matching signature in place. Use
`billion_version_collect.py` for a sibling output directory when either
binary changes. It pins the last committed parent shard, reads only the
parent's immutable records, copies its locked split, and continues at the
next unused world index. The global goal counts the inherited standalone
positives plus the new series' standalone positives. The child archive
records the two counts separately.

Each startup replays historical native frames and receipts, regenerates
those complete worlds, and compares byte-identical compiled programs,
exact requests and public publications, per-request gains, terminal
graphs and per-world accounting. The controls cover five source families
and all four policies. A mismatch aborts collection. This is empirical
compatibility on those controls. Each new shard still records the actual
toolchain signature and its native execution evidence.

The new process uses its own writer lock, partial file, shards and
checkpoint. A restart reconstructs counts from committed manifests and
restarts the next shard. It rejects duplicate compiled programs, world
gaps, changed provenance and a parent advanced past the pinned boundary.
The historical multi-request pilot only contributes its independently
audited first-request positives. New worlds use one request per Submit.
The physical external disk must retain at least 24 GiB free. Place all
temporary paths on that disk before starting Python.

December 3 launch, using the actual original policy and the new compiler:

```sh
bulk='/Volumes/Extreme SSD/eggfuse-experiments'
out="$bulk/billion-cell-corpus-v2-dec03"
tools='/Volumes/EggFuseOutputs/pointer-relations-dec03/legacy-tools'
python='/Volumes/EggFuseWorkspace/repositories/eggfuse_harmonic/.venv/bin/python'
export TMPDIR="$out/scratch" PYTHONDONTWRITEBYTECODE=1
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
mkdir -p "$TMPDIR"
"$python" -u billion_version_collect.py \
  --parent "$bulk/billion-cell-corpus" --parent-last-shard 1362 \
  --out "$out" --compiler "$tools/eggfuse-cell-compiler" \
  --runtime "$tools/cell_token_replay" \
  --weights "$bulk/conditional-value/continuation-exposure/relcell-d64-l2-ce-b16-s71-nall-t500000/weights-500000.pt"
```

The parent supplied 86,256 programs and 199,869,333 verified standalone
targets. Its toolchain has receiver SHA-256 prefix `7f875acb` and
compiler `01b4d7cd`. The new compiler has prefix `8c1b8b65`; the receiver
is byte-identical. The five original programs yielded identical results
for 16,563 issued requests. Their policy labels, statuses, program hashes
and terminal hashes are in `parity.json`. Use `progress.json` for committed
new-version totals. A partially written ZIP has no admitted targets.
