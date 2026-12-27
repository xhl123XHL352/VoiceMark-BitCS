import argparse
import json
import time
from pathlib import Path
import torch
from .common import dump, read_jsonl, write_jsonl, validate_manifest, stable_seed, seed_all, environment, digest, code_fingerprint
from .model import VoiceMark, load_audio, save_audio
from .metrics import candidates, bit_metrics, quality
from .attacks import LIGHT, PARAMETERS, apply


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--manifest", required=True)
    p.add_argument("--assets", default="assets/voicemark")
    p.add_argument("--out", required=True)
    p.add_argument("--device", choices=["auto", "cpu", "cuda"], default="auto")
    p.add_argument("--threads", type=int, default=4)
    p.add_argument("--seed", type=int, default=2025)
    p.add_argument("--attacks", nargs="+", choices=LIGHT, default=["identity"])
    p.add_argument("--quality", choices=["basic", "full"], default="basic")
    p.add_argument("--resume", action="store_true")
    p.add_argument("--max-seconds", type=float, default=30)
    a = p.parse_args()
    seed_all(a.seed)
    rows = validate_manifest(a.manifest)
    if len(a.attacks) != len(set(a.attacks)):
        raise ValueError("Duplicate attacks")
    if a.quality == "full":
        import pesq, pystoi  # Fail before incurring inference cost.
    if "mp3_64k" in a.attacks:
        import subprocess
        subprocess.run(["ffmpeg", "-version"], check=True, capture_output=True)
    output = Path(a.out).resolve()
    output.mkdir(parents=True, exist_ok=True)
    model = VoiceMark(a.assets, a.device, a.threads)
    protocol = {"version": 1, "code_sha256": code_fingerprint(), "manifest": [{**v, "audio": Path(v["audio"]).name} for v in rows], "seed": a.seed, "attacks": a.attacks, "parameters": PARAMETERS,
                "quality": a.quality, "device": model.device, "torch": torch.__version__, "max_seconds": a.max_seconds,
                "assets": model.lock, "candidate_policy": "99 unique random nontruth; per-sample fixed; ties uniformly random in expectation",
                "presence_threshold": .01, "threshold_source": "demo heuristic, not calibrated"}
    meta = output / "protocol.json"
    if meta.exists():
        if not a.resume or json.loads(meta.read_text(encoding="utf-8")) != protocol:
            raise ValueError("Existing run differs or --resume absent; use a new --out directory")
    else:
        if (output / "results.jsonl").exists():
            raise ValueError("Results exist without protocol")
        dump(meta, protocol)
    if not (output / "environment.json").exists():
        dump(output / "environment.json", environment())
    dump(output / "load_report.json", model.load_report)
    results_path = output / "results.jsonl"
    results = read_jsonl(results_path) if results_path.exists() else []
    completed = {r["id"] for r in results}
    # Per-utterance commits: interrupted utterances rerun completely, with the same seed and no double counting.
    for item in rows:
        uid, bits = item["id"], item["watermark"]
        if uid in completed:
            cached = [r for r in results if r["id"] == uid]
            for r in cached:
                path = output / r["audio"]
                if not path.is_file() or digest(path) != r["audio_sha256"]:
                    raise ValueError("Resume artifact missing/modified: " + str(path))
            continue
        start = time.perf_counter()
        sample_dir = output / "audio" / uid
        x = load_audio(item["audio"], a.max_seconds)
        save_audio(sample_dir / "original.wav", x)
        x = load_audio(sample_dir / "original.wav", a.max_seconds)
        embedded = model.embed(x, bits)
        bank = candidates(bits, stable_seed(a.seed, uid + ":bank"))
        dump(output / "candidates" / (uid + ".json"), bank)
        pending = []
        conditions = [("original", x, False), ("codec_reconstruction", embedded["recon"], False)]
        # Quantize and reload the prompt before attacks, matching files fed to voice cloning.
        wm_clip = save_audio(sample_dir / "watermarked.wav", embedded["recon_wm"])
        wm = load_audio(sample_dir / "watermarked.wav", a.max_seconds)
        conditions += [("wm_" + attack, apply(wm, attack, stable_seed(a.seed, uid + ":" + attack)), True) for attack in a.attacks]
        for condition, signal, positive in conditions:
            audio_path = sample_dir / (condition + ".wav")
            clipping = save_audio(audio_path, signal)
            saved = load_audio(audio_path, a.max_seconds)
            prob, prediction = model.decode(saved)
            result = {"id": uid, "speaker": item.get("speaker", uid), "source": item.get("source", "custom"),
                      "condition": condition, "positive": positive, "watermark": bits, "prediction": prediction,
                      "presence_score": prob, "presence_at_001": int(prob >= .01),
                      "audio": audio_path.relative_to(output).as_posix(), "audio_sha256": digest(audio_path),
                      "clipped_fraction_before_pcm": clipping, "embedding_clipped_fraction": wm_clip,
                      "quality": quality(x, saved, perceptual=a.quality == "full")}
            # Negative controls have no ground truth watermark: do not assign them a fictitious ACC or FAR.
            if positive:
                result.update(bit_metrics(bits, prediction, bank))
            pending.append(result)
        elapsed = time.perf_counter() - start
        for result in pending:
            result["sample_wall_seconds"] = elapsed
        results += pending
        write_jsonl(results_path.with_suffix(".tmp"), results)
        results_path.with_suffix(".tmp").replace(results_path)
        print(f"{uid}: {len(pending)} conditions, {elapsed:.2f}s", flush=True)
    dump(output / "completion.json", {"complete": True, "samples": len(rows), "rows": len(results),
                                      "results_sha256": digest(results_path), "protocol_sha256": digest(meta)})


if __name__ == "__main__":
    main()
