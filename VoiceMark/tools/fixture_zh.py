"""Verify the extra Mandarin acceptance fixture against the original public FLEURS archive."""
from pathlib import Path
import argparse,csv,hashlib,io,json,sys,tarfile
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import soundfile as sf
from lab.fetch_corpora import FILES,FLEURS,valid

def select(cache):
    tsv=cache/"mandarin.tsv"
    archive=cache/"mandarin.tar.gz"
    for p in (tsv,archive):
        if not valid(p,FILES[p.name][1]):raise ValueError("Unverified source: "+p.name)
    index={r[1]:r for r in csv.reader(tsv.read_text(encoding="utf8").splitlines(),delimiter="\t",quoting=csv.QUOTE_NONE)}
    used={json.loads(s)["sentence_id"] for s in (ROOT/"lab/mandarin.jsonl").read_text(encoding="utf8").splitlines()}
    if len(used)!=200:raise ValueError("Expected the original set of 200 sentence IDs.")
    with tarfile.open(archive,"r|gz") as tar:
        for member in tar:
            p=Path(member.name)
            if not member.isfile() or p.suffix.lower()!=".wav" or p.name not in index:continue
            idx,name,transcript,*_=index[p.name]
            if idx in used:continue
            if member.size>10000000:raise ValueError("Oversize member")
            raw=tar.extractfile(member).read()
            info=sf.info(io.BytesIO(raw))
            if info.samplerate!=16000 or info.channels!=1 or not 3<=info.duration<=10:continue
            origin=dict(source="Google FLEURS cmn_hans_cn test",license="CC BY 4.0",revision=FLEURS,
                        archive_url=FILES[archive.name][0][0],archive_sha256=FILES[archive.name][1],
                        metadata_url=FILES[tsv.name][0][0],metadata_sha256=hashlib.sha256(tsv.read_bytes()).hexdigest(),
                        rule="First 3–10 s mono 16 kHz WAV in archive order with sentence ID absent from lab/mandarin.jsonl",
                        member=member.name,sha256=hashlib.sha256(raw).hexdigest(),duration=info.duration,
                        sentence_id=idx,speaker=None,ref_text=transcript)
            return raw,(json.dumps(origin,indent=2,ensure_ascii=False)+"\n").encode("utf8")
    raise ValueError("No eligible utterance.")

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("cache",type=Path,help="Folder with verified mandarin.tar.gz and mandarin.tsv")
    ap.add_argument("--out",type=Path,help="Recreate in a new directory. By default compare only.")
    args=ap.parse_args()
    raw,meta=select(args.cache)
    out=args.out or ROOT/"tests/fixtures"
    if args.out:out.mkdir(parents=True,exist_ok=False)
    for name,buf in [("fresh-zh.wav",raw),("origin-zh.json",meta)]:
        f=out/name
        if args.out:
            with f.open("xb") as s:s.write(buf)
        if f.read_bytes()!=buf:raise ValueError("Mismatch: "+name)
    print(meta.decode("utf8"))
if __name__=="__main__":main()
