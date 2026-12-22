import argparse
import tarfile
import urllib.request
from pathlib import Path
from .common import digest

SHA256 = "39fde525e59672dc6d1551919b1478f724438a95aa55f874b576be21967e6c23"
# Checksum from torchaudio v2.5.1 official dataset loader.
MIRRORS = ["https://openslr.magicdatatech.com/resources/12/test-clean.tar.gz",
           "https://openslr.trmal.net/resources/12/test-clean.tar.gz",
           "https://openslr.elda.org/resources/12/test-clean.tar.gz"]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--root", default="data")
    p.add_argument("--url", help="Override the official OpenSLR mirror list")
    a = p.parse_args()
    root = Path(a.root).resolve()
    root.mkdir(parents=True, exist_ok=True)
    archive = root / "test-clean.tar.gz"
    if not archive.exists() or digest(archive) != SHA256:
        part = archive.with_suffix(".part")
        print("Downloading LibriSpeech test-clean (~346 MB); no GPU needed", flush=True)
        failures = []
        for url in ([a.url] if a.url else MIRRORS):
            try:
                with urllib.request.urlopen(url, timeout=60) as src, part.open("wb") as dst:
                    while chunk := src.read(1024 * 1024):
                        dst.write(chunk)
                if digest(part) != SHA256:
                    raise RuntimeError("LibriSpeech checksum mismatch")
                part.replace(archive)
                break
            except Exception as e:
                failures.append(f"{url}: {e}")
                print(failures[-1], flush=True)
        else:
            raise RuntimeError("All dataset downloads failed. Supply --url or place the verified test-clean.tar.gz under --root.\n" + "\n".join(failures))
    # Reject links and path traversal before extraction on Python 3.10.
    with tarfile.open(archive) as tar:
        for m in tar.getmembers():
            target = (root / m.name).resolve()
            if not target.is_relative_to(root) or not (m.isfile() or m.isdir()):
                raise ValueError("Unsafe archive member: " + m.name)
        tar.extractall(root)
    print(root / "LibriSpeech/test-clean")


if __name__ == "__main__":
    main()
