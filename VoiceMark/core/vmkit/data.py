import argparse
import random
from pathlib import Path
import soundfile as sf
from .common import stable_seed, write_jsonl, dump, digest


def bitstring(seed, key):
    return f"{random.Random(stable_seed(seed, key)).randrange(65536):016b}"


def main():
    p = argparse.ArgumentParser()
    p.add_argument("mode", choices=["demo", "librispeech"])
    p.add_argument("--root", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--count", type=int, default=32)
    p.add_argument("--seed", type=int, default=2025)
    a = p.parse_args()
    root = Path(a.root).resolve()
    if a.mode == "demo":
        rows = [{"id": "demo_" + f.stem, "audio": str(f), "watermark": bitstring(a.seed, f.stem),
                 "source": "official_demo", "speaker": "unknown_" + f.stem, "ref_text": "", "target_text": ""}
                for f in sorted((root / "audios").glob("*.wav"))]
    else:
        # Use whole utterances (3-10 s). Cropping while retaining full transcripts would corrupt TTS conditioning.
        pool = []
        for transcript in sorted(root.rglob("*.trans.txt")):
            for line in transcript.read_text(encoding="utf-8").splitlines():
                uid, text = line.split(" ", 1)
                audio = transcript.parent / (uid + ".flac")
                if not audio.exists():
                    continue
                duration = sf.info(audio).duration
                if 3 <= duration <= 10:
                    pool.append({"id": uid, "audio": str(audio), "ref_text": text,
                                 "speaker": uid.split("-")[0], "duration": duration,
                                 "source": "LibriSpeech-test-clean-subset", "watermark": bitstring(a.seed, uid)})
        random.Random(a.seed).shuffle(pool)
        # Speaker-balanced round robin, to reduce domination by a handful of speakers.
        by_speaker = {}
        for r in pool:
            by_speaker.setdefault(r["speaker"], []).append(r)
        speakers = sorted(by_speaker)
        random.Random(a.seed).shuffle(speakers)
        rows = []
        while len(rows) < a.count and any(by_speaker.values()):
            for spk in speakers:
                if by_speaker[spk] and len(rows) < a.count:
                    rows.append(by_speaker[spk].pop())
        if len(rows) < a.count or len(rows) < 2:
            raise ValueError(f"Requested {a.count}, only {len(rows)} suitable utterances")
        for i, row in enumerate(rows):
            alternatives = [r for r in rows if r["speaker"] != row["speaker"] and r["ref_text"] != row["ref_text"]]
            if not alternatives:
                raise ValueError("Need >=2 distinct speakers and target texts")
            selected = random.Random(stable_seed(a.seed, row["id"] + ":target")).choice(alternatives)
            row.update(target_text=selected["ref_text"], target_id=selected["id"])
    if not rows:
        raise ValueError("No audio found")
    write_jsonl(a.out, rows)
    dump(str(a.out) + ".meta.json", {"seed": a.seed, "count": len(rows), "mode": a.mode,
         "manifest_sha256": digest(a.out), "selection": "whole utterances; 3-10 seconds; speaker round robin" if a.mode != "demo" else "all 5 official demo files",
         "paper_test_split": False})
    print(f"Wrote {len(rows)} rows to {a.out}")


if __name__ == "__main__":
    main()
