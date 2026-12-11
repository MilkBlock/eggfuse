#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
out=$1
mkdir -p "$out"
export CEM_ROOT_CREDIT=1 CEM_COMPACT_ARCHIVE=1 CEM_TRAIN_SEED=71 CEM_TRAIN_FCD=1
for width in 208 416; do
    for arm in A B C D E; do
        export CEM_TRAIN_WIDTH="$width" CEM_COMPOSE_ARM="$arm"
        name="w$width-$arm"
        if ! ./run "$PWD/neural_bake/train.py" dynamic "$out/$name" 16 > "$out/$name.log" 2>&1; then
            echo "failed $name"
        fi
    done
done
