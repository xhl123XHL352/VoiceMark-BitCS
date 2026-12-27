"""Rebuild only the additional evaluation waveforms from verified source archives."""
import io,csv,hashlib,itertools,random,json,tarfile,sys,argparse
from collections import defaultdict,Counter
from pathlib import Path
LAB=Path(__file__).resolve().parent
ROOT=LAB.parent
sys.path[:0]=[str(ROOT),str(ROOT/"core")]
import soundfile as sf
from lab.fetch_corpora import FILES,valid
from studio.decision import WORDS
from vmkit.common import read_jsonl,digest

def h(x):
    return hashlib.sha256(x.encode() if isinstance(x,str) else x).hexdigest()
def key(r):
    return h("VM-v2-pick:"+r["id"])
def draw(uid):
    rng=random.Random(int(h("VM-v2-unknown:"+uid),16))
    while True:
        code=f"{rng.randrange(65536):016b}"
        if code not in WORDS:return code
def choose(cache,folder,name,old):
    archive=cache/(name+".tar.gz")
    if not valid(archive,FILES[archive.name][1]):raise ValueError("Unverified source "+name)
    mandarin=name=="mandarin"
    if mandarin:
        tsv=cache/"mandarin.tsv"
        if not valid(tsv,FILES[tsv.name][1]):raise ValueError("Bad TSV")
        info={r[1]:r for r in csv.reader(tsv.read_text(encoding="utf8").splitlines(),delimiter="\t",quoting=csv.QUOTE_NONE)}
    pool=defaultdict(list)
    with tarfile.open(archive,"r|gz") as tar:
        for member in tar:
            p=Path(member.name)
            if not member.isfile() or p.suffix.lower()!=(".wav" if mandarin else ".flac"):continue
            if mandarin and p.name not in info:continue
            if member.size>10000000:raise ValueError("Oversize member")
            x=tar.extractfile(member).read()
            q=sf.info(io.BytesIO(x))
            if q.samplerate!=16000 or q.channels!=1 or not 3<=q.duration<=10:continue
            uid=("zh-"+p.stem) if mandarin else p.stem
            speaker=None if mandarin else uid.split("-")[0]
            if speaker and speaker in old:continue
            r=dict(id=uid,speaker=speaker,source=name,duration=q.duration,
                   audio=f"{name}/{uid}{p.suffix}",archive_member=member.name,input_sha256=h(x),raw=x)
            if mandarin:
                meta=info[p.name]
                r.update(sentence_id=meta[0],ref_text=meta[2])
            pool[speaker].append(r)
    chosen=[]
    if not mandarin:
        for speaker,items in sorted(pool.items()):
            if len(items)<10:raise ValueError(f"{speaker}: fewer than ten eligible files")
            chosen.extend(sorted(items,key=key)[:10])
        old.update(pool)
    else:
        used=set()
        for r in sorted(pool[None],key=key):
            if r["sentence_id"] in used:continue
            used.add(r["sentence_id"])
            chosen.append(r)
            if len(chosen)==200:break
        assert len(chosen)==200
    assert chosen and len(chosen)==len({r["input_sha256"] for r in chosen})
    for i,r in enumerate(chosen):
        b=r.pop("raw")
        r.update(registered=WORDS[i%10],unknown=draw(r["id"]))
        dest=folder/"dataset"/r["audio"]
        dest.parent.mkdir(exist_ok=True,parents=True)
        if dest.exists():assert digest(dest)==h(b)
        else:dest.write_bytes(b)
    txt="".join(json.dumps(r,ensure_ascii=False)+"\n" for r in chosen)
    path=folder/"lab"/(name+".jsonl")
    path.parent.mkdir(exist_ok=True,parents=True)
    if path.exists():assert path.read_bytes()==txt.encode("utf8")
    else:path.write_bytes(txt.encode("utf8"))
    print(name,"eligible",sum(map(len,pool.values())),"selected",len(chosen),"speakers",len(pool) if not mandarin else "N/A",digest(path),flush=True)
    return chosen
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("cache",type=Path)
    ap.add_argument("--root",type=Path,required=True,help="Root of the new data tree")
    a=ap.parse_args()
    rows=[]
    for p in [LAB/"libri.jsonl",LAB/"vctk.jsonl",ROOT/"core/data/libri32.jsonl",ROOT/"core/data/vctk/test.jsonl"]:
        rows.extend(read_jsonl(p))
    with (LAB/"open.csv").open(encoding="utf-8-sig",newline="") as f:rows.extend(csv.DictReader(f))
    old={r["speaker"] for r in rows}
    hashes={r.get("input_sha256",r.get("audio_sha256")) for r in rows}
    for group in ("dev-clean","dev-other","mandarin"):
        batch=choose(a.cache,a.root,group,old)
        new={r["input_sha256"] for r in batch}
        assert new.isdisjoint(hashes)
        hashes.update(new)
if __name__=="__main__":main()
