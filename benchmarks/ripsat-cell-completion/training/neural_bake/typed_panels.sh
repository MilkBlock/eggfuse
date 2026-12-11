#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
for name in w208-D w208-A w208-E w416-A w416-D w416-E; do
    folder=$1/$name
    while [ ! -f "$folder/working-16.pt" ]; do
        if grep -q Traceback "$folder.log" 2>/dev/null; then exit 1; fi
        sleep 10
    done
    for mask in ref recipe 1; do
        CEM_TYPED_INPUTS=$mask ./run "$PWD/neural_bake/evaluate_composition.py" "$folder" "$2"
    done
done
