"""Read eight historical watermarked *input* WAVs only. Do not import any old predictions."""
from pathlib import Path
import re,base64,hashlib,json,sys,argparse,zipfile,io,wave
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"core")]
from lab.trial import read,sha
from vmkit.common import read_jsonl,dump
DEMO="02f452b551f223242a45150995707e8f752c22538ebe90680582c66e0c066bb0"
PACKAGE="f8159c3c13e27d405abdcb74f1f6d92b82b305c5441d0c7f328bc0800a4204f8"
INDEX="VoiceMark/results/runs/libri32/results.jsonl"
TARGET=ROOT/"samples/demo-inputs"

def extract(demo,project,out):
    if sha(demo)!=DEMO or sha(project)!=PACKAGE:raise ValueError("Use the original two input files.")
    chosen=read_jsonl(ROOT/"core/data/libri32.jsonl")[:8]
    with zipfile.ZipFile(project) as z:
        raw=z.read(INDEX)
        lookup={r["id"]:r["audio_sha256"] for r in map(json.loads,raw.decode("utf8").splitlines()) if r["condition"]=="wm_identity"}
    needed={lookup[r["id"]]:r["id"] for r in chosen}
    assert len(needed)==8
    sounds={}
    for match in re.finditer(rb'"wav"\s*:\s*"(UklGR[0-9A-Za-z+/=]+)"',demo.read_bytes()):
        b=base64.b64decode(match.group(1),validate=True)
        h=hashlib.sha256(b).hexdigest()
        if h in needed:sounds[h]=b
    assert set(needed)==set(sounds)
    paths=[]
    for h,uid in needed.items():
        b=sounds[h]
        with wave.open(io.BytesIO(b),"rb") as f:
            assert f.getframerate()==16000 and f.getnchannels()==1 and f.getsampwidth()==2 and f.getnframes()>8000
        paths.append(dict(id=uid,sha256=h,file=uid+".wav",bytes=len(b)))
    meta=dict(scope="Archived prompt inputs for the matched MaskGCT replay only. No reference outputs or predictions.",
              demo_sha256=DEMO,archive_sha256=PACKAGE,archive_entry=INDEX,entry_sha256=hashlib.sha256(raw).hexdigest(),
              files=paths)
    out.mkdir(parents=True,exist_ok=True)
    for f in paths:
        target=out/f["file"]
        if target.exists():assert sha(target)==f["sha256"]
        else:
            with target.open("xb") as fp:fp.write(sounds[f["sha256"]])
    file=out/"index.json"
    if file.exists():assert read(file)==meta
    else:dump(file,meta)
    print("Verified historical prompt WAVs",len(paths),"bytes",sum(r["bytes"] for r in paths))

if __name__=="__main__":
    if not __debug__:raise SystemExit("Use normal Python")
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("demo",type=Path)
    ap.add_argument("project",type=Path)
    ap.add_argument("--out",type=Path,default=TARGET)
    a=ap.parse_args()
    extract(a.demo,a.project,a.out)
