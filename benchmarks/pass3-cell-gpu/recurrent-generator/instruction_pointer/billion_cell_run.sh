#!/bin/sh
# Re-enter the current immutable shard sequence after a shutdown or disk pause.
set -eu
cd "$(dirname "$0")"
. ./experiment_storage.sh
corpus="$ARTIFACT_ROOT/billion-cell-corpus"
experiments="$ARTIFACT_ROOT/conditional-value"
mkdir -p "$corpus/scratch"
export TMPDIR="$corpus/scratch" PYTHONDONTWRITEBYTECODE=1
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
if [ "${1:-}" = start ]; then
    shift
    exec "${PYTHON:-/tmp/prefix-ml/bin/python}" - "$corpus" "$PWD/billion_cell_run.sh" "$@" <<'PY'
import fcntl
import subprocess
import sys
from pathlib import Path

home = Path(sys.argv[1])
with (home / "writer.lock").open("a") as lock:
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print("Collection is already active. See", home / "progress.json")
        sys.exit(0)
with (home / "producer-live.log").open("ab") as out, (home / "producer-errors.log").open("ab") as err:
    process = subprocess.Popen(["/bin/sh", sys.argv[2], *sys.argv[3:]], stdin=subprocess.DEVNULL,
                               stdout=out, stderr=err, start_new_session=True, close_fds=True)
print("Started collector", process.pid, "with journal", home / "producer-live.log")
PY
fi
exec /usr/bin/nice -n 15 "${PYTHON:-/tmp/prefix-ml/bin/python}" -u billion_cell_corpus.py \
    --out "$corpus" --scratch "$TMPDIR" --previous "$experiments/relational-foundation" \
    --runtime "${CELL_REPLAY:-/tmp/cost-audit-build/release/examples/cell_token_replay}" \
    --compiler "${CELL_COMPILER:-/tmp/cost-audit-build/release/eggfuse-cell-compiler}" \
    --weights "$experiments/continuation-exposure/relcell-d64-l2-ce-b16-s71-nall-t500000/weights-500000.pt" \
    --goal 1000000000 --shard-worlds 64 --page 1 --reserve-gib 24 "$@"
