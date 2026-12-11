#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
out=$1
export CEM_COMPACT_ARCHIVE=1 CEM_ROOT_CREDIT=1 CEM_TRAIN_SEED=71 CEM_TRAIN_WIDTH=208 CEM_COMPOSE_ARM=D
for group in nested first pure; do
    name=w208-D-$group
    if [ "$group" = pure ]; then
        unset CEM_HIGHER_TEACHER_DIR CEM_COMPOSE_TEACHER
        export CEM_TRAIN_FCD=0
    else
        export CEM_TRAIN_FCD=1 CEM_HIGHER_TEACHER_DIR="$out" CEM_COMPOSE_TEACHER="$group"
    fi
    ./run "$PWD/neural_bake/train.py" dynamic "$out/$name" 16 > "$out/$name.log" 2>&1
done
