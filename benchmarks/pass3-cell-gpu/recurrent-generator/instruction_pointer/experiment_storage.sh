# Source before starting research processes on the project Mac.
cell_external_volume='/Volumes/Extreme SSD'
cell_apfs_volume='/Volumes/EggFuseWorkspace'
for cell_volume in "$cell_external_volume" "$cell_apfs_volume"; do
  if [ ! -d "$cell_volume" ] || [ "$(stat -f '%d' "$cell_volume")" = "$(stat -f '%d' /Volumes)" ]; then
    echo "External experiment volume is not mounted: $cell_volume" >&2
    return 1
  fi
  cell_available_kib=$(df -Pk "$cell_volume" | awk 'END { print $4 }')
  if ! [ "$cell_available_kib" -gt 0 ] 2>/dev/null; then
    echo "No verified free space on external experiment volume: $cell_volume" >&2
    return 1
  fi
done
export ARTIFACT_ROOT="${ARTIFACT_ROOT:-$cell_external_volume/eggfuse-experiments}"
export CELL_SWANLOG="${CELL_SWANLOG:-$cell_apfs_volume/CellFoundation/SwanLab}"
export TMPDIR="$cell_external_volume/eggfuse-experiments/architecture-training-scratch"
for cell_path in "$ARTIFACT_ROOT" "$TMPDIR" "$CELL_SWANLOG" "${PARTNER_INDEX_OUT:-$ARTIFACT_ROOT}"; do
  cell_resolved=$(python3 -c 'import os,sys; print(os.path.realpath(sys.argv[1]))' "$cell_path") || return 1
  case "$cell_resolved" in
    "$cell_external_volume"/*|"$cell_apfs_volume"/*) ;;
    *) echo "Experiment writes must be on the external SSD: $cell_resolved" >&2; return 1 ;;
  esac
done
export XDG_CACHE_HOME="$cell_apfs_volume/CellFoundation/cache"
export TORCH_HOME="$XDG_CACHE_HOME/torch"
export HF_HOME="$XDG_CACHE_HOME/huggingface"
export MPLCONFIGDIR="$XDG_CACHE_HOME/matplotlib"
mkdir -p "$TMPDIR" "$CELL_SWANLOG" "$XDG_CACHE_HOME" || return 1
