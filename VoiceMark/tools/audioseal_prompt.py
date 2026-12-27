"""Identify an archived AudioSeal reference WAV. Extract no cloned outputs or predicted bits."""
from pathlib import Path
import sys,zipfile,json,re,base64,hashlib,io,wave,argparse
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"core")]
from tools.extract_prompt_inputs import DEMO,PACKAGE
from lab.trial import sha,read
from vmkit.common import dump

def extract(demo,project,out):
    if sha(demo)!=DEMO or sha(project)!=PACKAGE:raise ValueError("Use original files.")
    source="VoiceMark/results/runs/"
    with zipfile.ZipFile(project) as z:
        def rows(s):return list(map(json.loads,z.read(source+s).decode("utf8").splitlines()))
        from_edits={r["id"]:r["sha256"] for r in rows("edits8/measurements.jsonl")
                    if r["condition"]=="identity" and r["method"]=="AudioSeal"}
        cloned={r["id"]:r["prompt_sha256"] for r in rows("cosy_controls/clones.jsonl")
                if r["method"]=="AudioSeal"}
    assert len(from_edits)==8 and from_edits==cloned
    by_digest={v:k for k,v in cloned.items()}
    found={}
    for piece in re.finditer(rb'"(UklGR[0-9A-Za-z+/=]+)"',demo.read_bytes()):
        data=base64.b64decode(piece.group(1),validate=True)
        h=hashlib.sha256(data).hexdigest()
        if h in by_digest:found[by_digest[h]]=data
    assert set(found)=={"4507-16021-0051"}
    out.mkdir(parents=True,exist_ok=True)
    for uid,wav in found.items():
        with wave.open(io.BytesIO(wav)) as f:
            assert f.getnchannels()==1 and f.getframerate()==16000 and f.getsampwidth()==2 and f.getnframes()>8000
        target=out/(uid+".wav")
        if target.exists():assert sha(target)==cloned[uid]
        else:
            with target.open("xb") as t:t.write(wav)
    facts=dict(scope="AudioSeal identity prompts referenced by the original CosyVoice controls. Inputs only.",
               archive=PACKAGE,demo=DEMO,sha256=cloned,found=sorted(found))
    index=out/"index.json"
    if index.is_file():assert read(index)==facts
    else:index.write_text(json.dumps(facts,ensure_ascii=False,indent=2)+"\n",encoding="utf8",newline="\n")
    print("Archived AudioSeal prompt WAVs found:",facts["found"],"of",len(cloned))
if __name__=="__main__":
    if not __debug__:raise SystemExit("Do not use -O.")
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("demo",type=Path)
    p.add_argument("zip",type=Path)
    p.add_argument("--out",type=Path,default=ROOT/"samples/audioseal-input")
    a=p.parse_args()
    extract(a.demo,a.zip,a.out)
