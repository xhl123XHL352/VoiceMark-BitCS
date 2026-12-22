import argparse
from pathlib import Path
import zipfile
from .common import ROOT


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--out", default="outputs/run_evidence.zip")
    a = p.parse_args()
    out = Path(a.out).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for folder in ("runs", "data", "configs"):
            for f in (ROOT / folder).rglob("*"):
                if f.is_file() and (folder == "runs" or f.suffix in (".json", ".jsonl")):
                    z.write(f, f.relative_to(ROOT).as_posix())
    print(out)


if __name__ == "__main__":
    main()
