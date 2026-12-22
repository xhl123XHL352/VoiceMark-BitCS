#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
unset PYTHONPATH
export OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 OPENBLAS_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false
mode="$(cat .mode 2>/dev/null || echo cpu)"
py=.vm/bin/python
guard() {
  if [[ "$mode" == cuda ]]; then
    "$py" idle_only.py -- "$@"
  else
    CUDA_VISIBLE_DEVICES=-1 "$@"
  fi
}
cpu() { CUDA_VISIBLE_DEVICES=-1 "$@"; }
base=runs/libri32
fx=runs/f5_8
edit=runs/edits8
case "$1" in
  00)
    case "$mode" in cpu|cuda) ;; *) exit 2;; esac
    command -v ffmpeg >/dev/null
    command -v gcc >/dev/null
    python -c 'import sys; assert sys.version_info[:2]==(3,10), "Use Python 3.10"'
    mkdir -p data runs assets
    python -m venv .vm
    "$py" -m pip install -U pip
    "$py" -m pip install setuptools==80.10.2 wheel cython==3.0.12 numpy==1.26.4
    whl=cpu
    if [[ "$mode" == cuda ]]; then whl=cu121; fi
    "$py" -m pip install torch==2.5.1 torchaudio==2.5.1 --index-url "https://download.pytorch.org/whl/$whl"
    "$py" -m pip install -r requirements-core-linux.lock.txt pytest==8.3.5
    cpu "$py" -m pytest -q
    cpu "$py" -m vmkit.assets --dest assets/voicemark
    ;;
  01)
    cpu "$py" -m vmkit.data demo --root assets/voicemark --out data/demo.jsonl
    cpu "$py" -m vmkit.evaluate --device cpu --manifest data/demo.jsonl --out runs/smoke --resume
    cpu "$py" -m vmkit.report --run runs/smoke
    ;;
  02)
    if [[ -f data/flac/4507-16021-0051.flac && -f data/vctk/test.jsonl ]]; then
      cpu "$py" compact.py verify
    else
      cpu "$py" -m vmkit.download_data --root data --url https://www.openslr.org/resources/12/test-clean.tar.gz
      cpu "$py" -m vmkit.data librispeech --root data/LibriSpeech/test-clean --count 32 --out data/libri32.jsonl
      "$py" -m pip install pyarrow==18.1.0
      cpu "$py" vctk_subset.py
    fi
    guard "$py" -m vmkit.evaluate --device "$mode" --manifest data/libri32.jsonl --out "$base" --resume --threads 5
    cpu "$py" -m vmkit.report --run "$base"
    guard "$py" -m vmkit.evaluate --device "$mode" --manifest data/vctk/test.jsonl --out runs/vctk12 --resume
    cpu "$py" -m vmkit.report --run runs/vctk12
    ;;
  03)
    # Pinned import-only F5 environment. No training interface, no Gradio.
    "$py" -m pip install --no-deps -r runtime-linux.txt
    "$py" -m pip install --no-build-isolation pesq==0.0.4 pystoi==0.4.1
    cpu "$py" -c 'import torch,torchaudio,encodec,wavmark,audioseal,pyarrow,pesq,pystoi; from f5_tts.api import F5TTS'
    cpu "$py" -m vmkit.assets --group f5 --dest assets/f5
    cpu "$py" -m vmkit.assets --group vocos --dest assets/vocos
    cpu "$py" -c 'from compare import *; [fetch(Path("assets/extra"),k) for k in FILES]'
    ;;
  04)
    guard "$py" -m vmkit.clone --embed-run "$base" --count 8 --out "$fx" --device "$mode" --steps 32 --resume
    cpu "$py" -m vmkit.decode_clones --clones "$fx" --embed-run "$base" --device cpu
    cpu "$py" -m vmkit.report --run "$fx"
    cpu "$py" frames.py "$base" "$fx" runs/frames.json
    ;;
  05)
    cpu "$py" compare.py --prompts "$base" --out "$edit" --count 8 --threads 3
    cpu "$py" objective.py "$base" runs/quality_all.json --extra "$edit"
    cpu "$py" objective.py runs/vctk12 runs/vctk_quality.json
    for pair in libri32:32 vctk12:12; do
      item="${pair%:*}"
      cpu "$py" compare.py --prompts "runs/$item" --out "runs/quality_$item" --count "${pair#*:}" --methods Original AudioSeal --conditions identity encodec --threads 4
      cpu "$py" objective.py "runs/$item" "runs/full_$item.json" --extra "runs/quality_$item"
    done
    ;;
  06)
    guard "$py" clone_controls.py synthesize --device "$mode" --threads 7
    cpu "$py" clone_controls.py decode --device "$mode" --threads 4
    ;;
  07)
    cpu "$py" crosscheck.py
    cpu "$py" figure3.py
    cpu "$py" show.py runs VoiceMark.html
    cpu "$py" results.py runs REPORT.md
    cpu "$py" listening.py make --out listening
    ;;
  08)
    cpu "$py" fetch_other.py cosy assets/cosy
    guard .cosy/bin/python other_models.py cosy synthesize --repo external/CosyVoice --models assets/cosy --out runs/cosy8 --threads 5 --device "$mode"
    cpu "$py" other_models.py cosy decode --out runs/cosy8
    cpu "$py" frames.py "$base" runs/cosy8 runs/cosy8_frames.json --other
    ;;
  09)
    cpu "$py" fetch_other.py w2v assets/w2v
    cpu "$py" fetch_other.py mask assets/mask
    cpu .mask/bin/python mask_staged.py check
    for part in features codes semantic first full wave; do
      guard .mask/bin/python mask_staged.py "$part" --device "$mode" --threads 6
    done
    cpu "$py" mask_staged.py decode
    cpu "$py" frames.py "$base" runs/mask8 runs/mask8_frames.json --other
    ;;
  10)
    test -f runs/cosy8/decode.json
    guard .cosy/bin/python other_models.py cosy synthesize --repo external/CosyVoice --models assets/cosy --out runs/cosy_controls --methods AudioSeal Timbre WavMark --threads 5 --device "$mode"
    cpu "$py" other_models.py cosy decode --out runs/cosy_controls --methods AudioSeal Timbre WavMark
    ;;
  11)
    test -f runs/mask8/decode.json
    for part in features codes semantic first full wave; do
      guard .mask/bin/python mask_controls.py "$part" --device "$mode" --threads 6
    done
    cpu "$py" mask_controls.py decode
    ;;
  12)
    cpu .cosy/bin/python clone_audit.py
    ;;
  13)
    cpu "$py" sentence_case.py
    b=runs/sentences/libri32
    x=runs/sentences/f5_8
    guard "$py" -m vmkit.clone --embed-run "$b" --count 8 --out "$x" --device "$mode" --steps 32 --resume
    cpu "$py" -m vmkit.decode_clones --clones "$x" --embed-run "$b" --device cpu
    cpu "$py" frames.py "$b" "$x" runs/sentences/f5_8_frames.json
    cpu .cosy/bin/python clone_audit.py --runs runs/sentences
    ;;
  14)
    b=runs/sentences/libri32
    x=runs/sentences/cosy8
    guard .cosy/bin/python other_models.py cosy synthesize --repo external/CosyVoice --models assets/cosy --base "$b" --out "$x" --threads 5 --device "$mode"
    cpu "$py" other_models.py cosy decode --base "$b" --out "$x"
    cpu "$py" frames.py "$b" "$x" runs/sentences/cosy8_frames.json --other
    cpu .cosy/bin/python clone_audit.py --runs runs/sentences
    ;;
  15)
    for ds in vctk libri; do
      if [[ ! -f "scale/data/$ds.jsonl" ]]; then cpu "$py" scale_data.py "$ds"; fi
    done
    cpu "$py" scale_data.py verify
    ;;
  16|17)
    export ONEDNN_PRIMITIVE_CACHE_CAPACITY=4 DNNL_PRIMITIVE_CACHE_CAPACITY=4 LRU_CACHE_CAPACITY=4
    ds=vctk
    if [[ "$1" == 17 ]]; then ds=libri; fi
    guard "$py" scale_eval.py "$ds" --device "$mode" --threads 3
    ;;
  18)
    cpu "$py" scale_report.py --snapshot runs
    ;;
  *) echo 'Use bash run.sh 00 ... 18 (one stage at a time)'; exit 2;;
esac
