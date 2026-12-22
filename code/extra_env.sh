#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export CUDA_VISIBLE_DEVICES=-1
unset PYTHONPATH
name="$1"
[[ "$name" == cosy || "$name" == mask ]] || exit 2
mkdir -p external
repo(){
  local repo="$1" url="$2" hash="$3"
  if [[ ! -d "$repo/.git" ]]; then
    git init "$repo"
    git -C "$repo" remote add origin "$url"
    git -C "$repo" fetch --depth 1 origin "$hash"
    git -C "$repo" checkout --detach "$hash"
  fi
  [[ "$(git -C "$repo" rev-parse HEAD)" == "$hash" ]] || { echo 'Wrong commit in' "$repo"; exit 1; }
}
if [[ "$name" == cosy ]]; then
  repo external/CosyVoice https://github.com/FunAudioLLM/CosyVoice.git 06becc8476ae40d1cb9afe8143e7311e650a301c
  git -C external/CosyVoice submodule update --init --depth 1 third_party/Matcha-TTS
  [[ "$(git -C external/CosyVoice/third_party/Matcha-TTS rev-parse HEAD)" == dd9105b34bf2be2230f4aa1e4769fb586a3c824e ]]
else
  repo external/Amphion https://github.com/open-mmlab/Amphion.git 26f6883110181f1dbfe95c70a7c7dbaf4de5f42a
fi
py=".$name/bin/python"
python -m venv ".$name"
"$py" -m pip install --upgrade pip
"$py" -m pip install wheel setuptools==80.10.2 Cython==3.0.12 numpy==1.26.4
whl=cpu
if [[ "$(cat .mode 2>/dev/null || echo cpu)" == cuda ]]; then whl=cu121; fi
"$py" -m pip install torch==2.5.1 torchaudio==2.5.1 --index-url "https://download.pytorch.org/whl/$whl"
grep -Ev '^(torch|torchaudio|pyreadline3|win32-setctime|colorama|pywin32|openai-whisper|pyworld|onnxruntime)==' "observed-$name.txt" > ".$name/linux.txt"
"$py" -m pip install --no-deps -r ".$name/linux.txt"
if [[ "$name" == cosy ]]; then
  "$py" -m pip install --no-build-isolation --no-deps pyworld==0.3.5 openai-whisper==20240930
  "$py" -m pip install --no-deps onnxruntime==1.18.0
  PYTHONPATH="$PWD/external/CosyVoice:$PWD/external/CosyVoice/third_party/Matcha-TTS" "$py" -c 'from cosyvoice.cli.cosyvoice import CosyVoice'
else
  "$py" -c 'from transformers import Wav2Vec2BertModel; import espeakng_loader,phonemizer'
fi
