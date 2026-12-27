"""Recover dev split transcripts and choose one different target per utterance, without model outputs."""
from pathlib import Path
import argparse,sys,tarfile,json,hashlib
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"core")]
from lab.fetch_corpora import FILES,valid
from lab.trial import manifest,NEW

def normalized(text):
    return "".join(c.lower() for c in text if c.isalnum())

def texts(name,cache):
    if name=="mandarin":return {r["id"]:r["ref_text"] for r in manifest(name)}
    path=cache/(name+".tar.gz")
    if not valid(path,FILES[path.name][1]):raise ValueError("Please fetch and verify "+path.name)
    result={}
    with tarfile.open(path,"r|gz") as tar:
        for member in tar:
            if not member.isfile() or not member.name.endswith(".trans.txt"):continue
            if member.size>4*1024*1024:raise ValueError("Unexpected transcript size")
            for line in tar.extractfile(member).read().decode("utf8").splitlines():
                uid,ref=line.strip().split(maxsplit=1)
                if not ref or uid in result:raise ValueError(uid)
                result[uid]=ref
    return result

def choose(name,cache):
    src=manifest(name)
    words=texts(name,cache)
    ids=[r["id"] for r in src]
    lens={k:len(words[k].encode("utf8")) for k in ids}
    normals={k:normalized(words[k]) for k in ids}
    for row in src:
        uid=row["id"]
        possible=[r["id"] for r in src if (not row["speaker"] or row["speaker"]!=r["speaker"])
            and normals[uid]!=normals[r["id"]]]
        eligible=[k for k in possible if 4*lens[uid]<=5*lens[k]<=6*lens[uid]]
        if not eligible and possible:
            delta=min(abs(lens[k]-lens[uid]) for k in possible)
            eligible=[k for k in possible if abs(lens[k]-lens[uid])==delta]
        if not eligible:raise ValueError(f"no alternate sentence for {uid}")
        order=lambda v:hashlib.sha256(("VoiceMark-alternate:"+uid+":"+v).encode()).digest()
        target=min(eligible,key=order)
        yield dict(corpus=name,id=uid,ref_text=words[uid],target_id=target,target_text=words[target])

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("cache",type=Path)
    ap.add_argument("--out",type=Path,default=ROOT/"lab/clone_text.jsonl")
    a=ap.parse_args()
    rows=[]
    for name in NEW:
        data=list(choose(name,a.cache))
        print(name,len(data),flush=True)
        rows.extend(data)
    buffer="".join(json.dumps(r,ensure_ascii=False)+"\n" for r in rows).encode("utf8")
    if a.out.exists():
        if a.out.read_bytes()!=buffer:raise ValueError("Existing list differs. Choose another output")
    else:
        a.out.parent.mkdir(parents=True,exist_ok=True)
        with a.out.open("xb") as f:f.write(buffer)
    print(len(rows),hashlib.sha256(buffer).hexdigest())

if __name__=="__main__":main()
