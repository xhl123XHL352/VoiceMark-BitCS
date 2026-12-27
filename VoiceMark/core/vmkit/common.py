import hashlib
import json
import os
import platform
import random
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def code_fingerprint():
    return {p.name: digest(p) for p in sorted((ROOT / "vmkit").glob("*.py"))}


def digest(path, algorithm="sha256"):
    h = hashlib.new(algorithm)
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8 * 1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def dump(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    tmp.replace(path)


def read_jsonl(path):
    return [json.loads(s) for s in Path(path).read_text(encoding="utf-8-sig").splitlines() if s.strip()]


def write_jsonl(path, rows):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, ensure_ascii=False, allow_nan=False) + "\n" for r in rows), encoding="utf-8")


def stable_seed(seed, key):
    return int.from_bytes(hashlib.sha256(f"{seed}:{key}".encode()).digest()[:4], "big")


def seed_all(seed):
    import numpy as np
    import torch
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)
        torch.backends.cudnn.benchmark = False
        torch.backends.cudnn.deterministic = True


def environment():
    import importlib.metadata
    import torch
    result = {"python": sys.version, "platform": platform.platform(), "torch": torch.__version__,
              "cuda_runtime": torch.version.cuda, "cuda_available": torch.cuda.is_available(),
              "gpu": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None}
    # Reading installed metadata also works when unrelated global editable installs are stale.
    result["installed_packages"] = sorted({f"{d.metadata['Name']}=={d.version}" for d in importlib.metadata.distributions() if d.metadata.get("Name")})
    return result


def validate_manifest(path):
    import re
    rows = read_jsonl(path)
    if not rows:
        raise ValueError("Empty manifest")
    seen = set()
    for r in rows:
        if not re.fullmatch(r"[A-Za-z0-9_-]+", r["id"]):
            raise ValueError("id must use letters, digits, underscores or hyphens")
        if r["id"] in seen:
            raise ValueError("Duplicate id: " + r["id"])
        seen.add(r["id"])
        if not re.fullmatch("[01]{16}", r["watermark"]):
            raise ValueError("watermark must have exactly 16 bits")
        audio = Path(r["audio"])
        if not audio.is_absolute():
            audio = (Path(path).resolve().parent / audio).resolve()
        if not audio.is_file():
            raise FileNotFoundError(audio)
        r["audio"] = str(audio)
        if r.get("audio_sha256") and digest(audio) != r["audio_sha256"]:
            raise ValueError("Source digest mismatch for " + r["id"])
        r["audio_sha256"] = digest(audio)
    return rows
