"""Prepare the optional VoiceMark workbench using only the two compatible course checkpoints."""
import argparse, hashlib, json, os, shutil, tempfile, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent / "VoiceMark"
LOCK = ROOT / "locks" / "02-core.jsonl"
FILES = {
    "core/assets/voicemark/voicemark.pth": "ff9975b18ee175ad05ac0edac88583db468fd56867b3bcdd2efa6584de85bfe4",
    "core/assets/voicemark/speechtokenizer/pretrained_model/SpeechTokenizer.pt": "d04593b6c9a4b475f91ca481141a6ef5b23e6ac112f347dd2b2717f193c1c728",
}

def digest(source):
    h = hashlib.sha256()
    for block in iter(lambda: source.read(1 << 20), b""):
        h.update(block)
    return h.hexdigest()

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", nargs="?", type=Path, default=ROOT.parent/"VoiceMark_Weights.zip")
    parser.add_argument("--check-only", action="store_true", help="Verify the two files in the archive without installing them")
    args = parser.parse_args()
    if not args.archive.is_file():
        parser.error("Please supply the path to VoiceMark_Weights.zip")
    manifest = {r["path"]: r for r in map(json.loads, LOCK.read_text(encoding="utf-8").splitlines())}
    if {p: r["sha256"] for p,r in manifest.items()} != FILES:
        raise SystemExit("This helper requires the original VoiceMark/locks/02-core.jsonl")
    pending = []
    try:
        with zipfile.ZipFile(args.archive) as package:
            for rel, expected in FILES.items():
                source = "code/" + rel[len("core/"):]
                if package.namelist().count(source) != 1 or package.getinfo(source).file_size != manifest[rel]["bytes"]:
                    raise SystemExit(f"Missing or incorrect course asset: {source}")
                target = ROOT / rel
                if target.is_symlink() or not target.resolve().is_relative_to(ROOT.resolve()):
                    raise SystemExit(f"Unexpected asset destination: {rel}")
                if args.check_only:
                    with package.open(source) as stream:
                        if digest(stream) != expected:
                            raise SystemExit(f"Archive hash mismatch: {source}")
                    print("Verified", source)
                    continue
                if target.exists():
                    with target.open("rb") as stream:
                        if digest(stream) != expected:
                            raise SystemExit(f"Existing file differs; leaving it unchanged: {target}")
                    print("Already verified", rel)
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                with tempfile.NamedTemporaryFile(dir=target.parent, suffix=".part", delete=False) as out:
                    temp = Path(out.name)
                    pending.append((temp, target))
                    with package.open(source) as stream:
                        shutil.copyfileobj(stream, out, length=1 << 20)
                with temp.open("rb") as stream:
                    if digest(stream) != expected:
                        raise SystemExit(f"Archive hash mismatch: {source}")
        for temp,target in pending:
            if target.exists():
                raise SystemExit(f"Destination appeared during install: {target}")
            temp.rename(target)
            print("Installed", target.relative_to(ROOT))
    finally:
        for temp,_ in pending:
            temp.unlink(missing_ok=True)
    print("OK - both VoiceMark core assets match the workbench manifest.")

if __name__ == "__main__":
    main()
