import argparse
import json
from pathlib import Path
from .common import dump, digest, read_jsonl, write_jsonl, environment, stable_seed, code_fingerprint
from .model import VoiceMark, load_audio
from .metrics import bit_metrics, candidates


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--clones", required=True)
    p.add_argument("--embed-run", required=True)
    p.add_argument("--assets", default="assets/voicemark")
    p.add_argument("--device", choices=["auto", "cpu", "cuda"], default="auto")
    p.add_argument("--max-seconds", type=float, default=60)
    a = p.parse_args()
    root = Path(a.clones).resolve()
    embed = Path(a.embed_run).resolve()
    config = json.loads((root / "protocol.json").read_text())
    if config["embed_protocol_sha256"] != digest(embed / "protocol.json"):
        raise ValueError("Wrong embedding run")
    embed_protocol = json.loads((embed / "protocol.json").read_text(encoding="utf-8"))
    done = json.loads((root / "completion.json").read_text())
    if done["clones_sha256"] != digest(root / "clones.jsonl") or done["protocol_sha256"] != digest(root / "protocol.json"):
        raise ValueError("Incomplete or modified clone run")
    model = VoiceMark(a.assets, a.device)
    results = []
    for row in read_jsonl(root / "clones.jsonl"):
        audio = root / row["audio"]
        if digest(audio) != row["audio_sha256"]:
            raise ValueError("Modified cloned audio")
        score, bits = model.decode(load_audio(audio, a.max_seconds))
        result = {**row, "prediction": bits, "presence_score": score, "presence_at_001": int(score >= .01)}
        if row["positive"]:
            bank = json.loads((embed / "candidates" / (row["id"] + ".json")).read_text())
            if bank != candidates(row["watermark"], stable_seed(embed_protocol["seed"], row["id"] + ":bank")):
                raise ValueError("Candidate bank changed")
            result.update(bit_metrics(row["watermark"], bits, bank))
        # Text changes: waveform-aligned PESQ/STOI/SI-SNR against prompt would be invalid.
        results.append(result)
    write_jsonl(root / "results.jsonl", results)
    dump(root / "decode_environment.json", environment())
    dump(root / "decode_completion.json", {"complete": True, "rows": len(results), "results_sha256": digest(root / "results.jsonl"),
         "code_sha256": code_fingerprint(), "assets": model.lock, "max_seconds": a.max_seconds})


if __name__ == "__main__":
    main()
