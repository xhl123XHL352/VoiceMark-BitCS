#!/usr/bin/env bash
# Usage: bash paper_grid.sh vctk-000 [prepare|embed|edits|f5|cosy|mask|check|all]
# Running all jobs is expensive. The caller selects one disjoint job at a time.
set -euo pipefail
cd "$(dirname "$0")"
unset PYTHONPATH
export OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 OPENBLAS_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false
export ONEDNN_PRIMITIVE_CACHE_CAPACITY=4 DNNL_PRIMITIVE_CACHE_CAPACITY=4 LRU_CACHE_CAPACITY=4
key="$1"
part="${2:-all}"
mode="$(cat .mode 2>/dev/null || echo cpu)"
case "$mode" in cpu|cuda) ;; *) exit 2;; esac
case "$part" in prepare|embed|edits|f5|cosy|mask|check|all) ;; *) exit 2;; esac
py=.vm/bin/python
cpu(){ CUDA_VISIBLE_DEVICES=-1 "$@"; }
guard(){
    if [[ "$mode" == cuda ]]; then
        "$py" idle_only.py -- "$@"
    else
        cpu "$@"
    fi
}
cpu "$py" paper_grid.py prepare "$key"
job="scale/grid/$key"
runs="$job/runs"
base="$runs/libri32"
edit="$runs/edits8"
fx="$runs/f5_8"
if [[ "$part" == prepare ]]; then exit 0; fi
if [[ "$part" == embed || "$part" == all ]]; then
    guard "$py" -m vmkit.evaluate --manifest "$job/input.jsonl" --out "$base" --threads 3 --device "$mode" --resume
fi
if [[ "$part" == edits || "$part" == all ]]; then
    cpu "$py" compare.py --prompts "$base" --out "$edit" --count 8 --threads 3
    cpu "$py" objective.py "$base" "$runs/quality.json" --extra "$edit"
fi
if [[ "$part" == f5 || "$part" == all ]]; then
    guard "$py" -m vmkit.clone --embed-run "$base" --out "$fx" --device "$mode" --count 8 --steps 32 --resume
    cpu "$py" -m vmkit.decode_clones --clones "$fx" --embed-run "$base" --device cpu
    guard "$py" clone_controls.py synthesize --runs "$runs" --device "$mode" --threads 7
    cpu "$py" clone_controls.py decode --runs "$runs" --device "$mode" --threads 4
fi
if [[ "$part" == cosy || "$part" == all ]]; then
    cpu "$py" fetch_other.py cosy assets/cosy
    for sub in cosy8 cosy_controls; do
        methods=(Original VoiceMark)
        if [[ "$sub" == cosy_controls ]]; then methods=(AudioSeal Timbre WavMark); fi
        args=(--base "$base" --comparisons "$edit" --out "$runs/$sub" --count 8 --methods "${methods[@]}")
        guard .cosy/bin/python other_models.py cosy synthesize --repo external/CosyVoice --models assets/cosy --threads 5 --device "$mode" "${args[@]}"
        cpu "$py" other_models.py cosy decode "${args[@]}"
    done
fi
if [[ "$part" == mask || "$part" == all ]]; then
    cpu "$py" fetch_other.py w2v assets/w2v
    cpu "$py" fetch_other.py mask assets/mask
    for sub in mask8 mask_controls; do
        args=(--base "$base" --out "$runs/$sub")
        script=mask_staged.py
        if [[ "$sub" == mask_controls ]]; then
            script=mask_controls.py
            args+=(--comparisons "$edit")
        fi
        for stage in features codes semantic first full wave; do
            guard .mask/bin/python "$script" "$stage" --device "$mode" --threads 6 "${args[@]}"
        done
        cpu "$py" "$script" decode "${args[@]}"
    done
fi
if [[ "$part" == check || "$part" == all ]]; then
    cpu "$py" paper_grid.py check "$key"
fi
