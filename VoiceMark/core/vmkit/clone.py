"""Run F5 in its own environment. Only generated continuation is saved by the official API."""
import argparse
import json
import time
from pathlib import Path
import soundfile as sf
import torch
from .common import dump, digest, read_jsonl, write_jsonl, stable_seed, environment, code_fingerprint
from .assets import verify_group


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--embed-run", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--assets", default="assets")
    p.add_argument("--device", default="cuda", choices=["cpu", "cuda"])
    p.add_argument("--count", type=int, default=8)
    p.add_argument("--steps", type=int, default=32)
    p.add_argument("--seed", type=int, default=2025)
    p.add_argument("--resume", action="store_true")
    a = p.parse_args()
    if a.count < 1 or a.steps < 1:
        raise ValueError("count and steps must be positive")
    if a.device == "cuda" and not torch.cuda.is_available():
        raise RuntimeError("F5 requires available CUDA for --device cuda")
    root = Path(a.embed_run).resolve()
    completion = json.loads((root / "completion.json").read_text())
    if completion["results_sha256"] != digest(root / "results.jsonl") or completion["protocol_sha256"] != digest(root / "protocol.json"):
        raise ValueError("Embedding run has changed since completion")
    protocol = json.loads((root / "protocol.json").read_text(encoding="utf-8"))
    rows = protocol["manifest"][:a.count]
    if len(rows) < a.count:
        raise ValueError("Not enough manifest rows")
    result_index = {(r["id"], r["condition"]): r for r in read_jsonl(root / "results.jsonl")}
    for row in rows:
        if not row.get("ref_text", "").strip() or not row.get("target_text", "").strip():
            raise ValueError("F5 requires exact ref_text and distinct target_text; official demos have no transcripts. Use LibriSpeech stage 2.")
        if row["ref_text"].strip() == row["target_text"].strip():
            raise ValueError("Clone target must differ from reference text")
        for condition in ["original", "wm_identity"]:
            prior = result_index[(row["id"], condition)]
            if digest(root / prior["audio"]) != prior["audio_sha256"]:
                raise ValueError("Changed reference prompt")
    assets = Path(a.assets).resolve()
    f5lock = verify_group(assets / "f5", "f5")
    vocoslock = verify_group(assets / "vocos", "vocos")
    output = Path(a.out).resolve()
    output.mkdir(parents=True, exist_ok=True)
    config = {"code_sha256": code_fingerprint(), "f5_model": "F5TTS_Base", "f5_package": "1.1.4", "f5_assets": f5lock, "vocos_assets": vocoslock,
              "embed_protocol_sha256": digest(root / "protocol.json"), "seed": a.seed, "steps": a.steps,
              "device": a.device, "torch": torch.__version__, "ids": [r["id"] for r in rows],
              "preprocessing": "official F5 API silence clipping, RMS normalization and resampling; transcripts supplied; no ASR",
              "speed": 1., "cfg_strength": 2., "sway_sampling_coef": -1., "target_rms": .1}
    meta = output / "protocol.json"
    if meta.exists():
        if not a.resume or json.loads(meta.read_text()) != config:
            raise ValueError("Existing clone run differs; choose a new --out")
    else:
        dump(meta, config)
        dump(output / "environment.json", environment())
    import importlib.metadata
    if importlib.metadata.version("f5-tts") != "1.1.4":
        raise RuntimeError("Use the stage 3 environment with f5-tts==1.1.4")
    from f5_tts.api import F5TTS
    f5 = F5TTS(model="F5TTS_Base", ckpt_file=str(assets / "f5/F5TTS_Base/model_1200000.safetensors"),
               vocab_file=str(assets / "f5/F5TTS_Base/vocab.txt"), vocoder_local_path=str(assets / "vocos"), device=a.device)
    path = output / "clones.jsonl"
    results = read_jsonl(path) if path.exists() else []
    completed = {(r["id"], r["condition"]): r for r in results}
    for row in rows:
        for condition, prompt_name in [("f5_clean_prompt", "original.wav"), ("f5_wm_prompt", "wm_identity.wav")]:
            key = (row["id"], condition)
            if key in completed:
                existing = completed[key]
                if digest(output / existing["audio"]) != existing["audio_sha256"]:
                    raise ValueError("Changed clone output")
                continue
            prompt = root / "audio" / row["id"] / prompt_name
            target = output / "audio" / (row["id"] + "_" + condition + ".wav")
            target.parent.mkdir(parents=True, exist_ok=True)
            seed = stable_seed(a.seed, row["id"] + ":tts")  # Paired synthesis uses identical random seed.
            start = time.perf_counter()
            wav, sr, _ = f5.infer(ref_file=str(prompt), ref_text=row["ref_text"], gen_text=row["target_text"],
                                  nfe_step=a.steps, seed=seed, speed=1., remove_silence=False)
            sf.write(target, wav, sr, subtype="PCM_16")
            result = {**row, "condition": condition, "positive": condition == "f5_wm_prompt",
                      "audio": target.relative_to(output).as_posix(), "audio_sha256": digest(target),
                      "prompt": prompt.relative_to(root).as_posix(), "prompt_sha256": digest(prompt), "sample_rate": sr,
                      "tts_seed": seed, "wall_seconds": time.perf_counter() - start}
            results.append(result)
            write_jsonl(path.with_suffix(".tmp"), results)
            path.with_suffix(".tmp").replace(path)
            print(row["id"], condition, result["wall_seconds"], flush=True)
    dump(output / "completion.json", {"complete": True, "clones": len(results), "clones_sha256": digest(path),
                                      "protocol_sha256": digest(meta)})


if __name__ == "__main__":
    main()
