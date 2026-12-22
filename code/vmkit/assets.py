"""Download only immutable revisions and verify every byte before model loading."""
import argparse
import hashlib
import json
import os
import time
import urllib.request
from pathlib import Path
from .common import ROOT, digest


def verify(path, item):
    path = Path(path)
    if not path.is_file() or path.stat().st_size != item["size"]:
        return False
    if "sha256" in item:
        return digest(path) == item["sha256"]
    data = path.read_bytes()
    return hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest() == item["git_blob"]


def locked_assets(group="voicemark"):
    return json.loads((ROOT / "configs/assets.lock.json").read_text())[group]


def verify_group(directory, group="voicemark"):
    lock = locked_assets(group)
    bad = [item["path"] for item in lock["files"] if not verify(Path(directory) / item["path"], item)]
    if bad:
        raise RuntimeError("Missing/corrupt assets; rerun download: " + ", ".join(bad))
    return lock


def download_group(directory, group="voicemark"):
    directory = Path(directory)
    lock = locked_assets(group)
    endpoint = os.environ.get("HF_ENDPOINT", "https://huggingface.co").rstrip("/")
    prefix = "spaces/" if lock["repo_type"] == "space" else ""
    for item in lock["files"]:
        target = directory / item["path"]
        if verify(target, item):
            print("verified", item["path"], flush=True)
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        part = target.with_suffix(target.suffix + ".part")
        url = f"{endpoint}/{prefix}{lock['repo']}/resolve/{lock['revision']}/{item['path']}"
        for attempt in range(3):
            try:
                # Restart partial files; never append a server response without checking Range semantics.
                with urllib.request.urlopen(url, timeout=90) as src, part.open("wb") as dst:
                    while chunk := src.read(1024 * 1024):
                        dst.write(chunk)
                if not verify(part, item):
                    raise RuntimeError("Digest/size mismatch for " + item["path"])
                part.replace(target)
                print("downloaded", item["path"], flush=True)
                break
            except Exception:
                if attempt == 2:
                    raise
                time.sleep(2 * (attempt + 1))
    verify_group(directory, group)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--group", choices=["voicemark", "f5", "vocos"], default="voicemark")
    p.add_argument("--dest", required=True)
    p.add_argument("--verify-only", action="store_true")
    a = p.parse_args()
    (verify_group if a.verify_only else download_group)(a.dest, a.group)


if __name__ == "__main__":
    main()
