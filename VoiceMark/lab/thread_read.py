"""Hold each MaskGCT file fixed while changing the reader's CPU thread setting."""
from pathlib import Path
import sys,time,argparse,json,torch
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"core")]
from lab.trial import read,sha,now
from vmkit.common import dump,read_jsonl,write_jsonl,code_fingerprint
from studio.environment import actual,ASSETS
from vmkit.model import VoiceMark,load_audio

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--input",type=Path,required=True)
    ap.add_argument("--out",type=Path,required=True)
    ap.add_argument("--threads",type=int,required=True)
    a=ap.parse_args()
    if not __debug__:ap.error("Do not disable assertions")
    src=a.input.resolve()
    dest=a.out.resolve()
    if any((p/"FROZEN.json").exists() for p in (dest,*dest.parents)):ap.error("Use an unsealed --out.")
    assert read(src/"synthesize.json")["sha256"]==sha(src/"clones.jsonl")
    assert read(src/"decode.json")["sha256"]==sha(src/"results.jsonl")
    audio=read_jsonl(src/"clones.jsonl")
    assert len(audio)==16
    net=VoiceMark(ASSETS,"cpu",a.threads)
    assert torch.get_num_threads()==a.threads
    meta=dict(environment=actual("cpu"),script=sha(Path(__file__)),code=code_fingerprint(),reader=net.lock["revision"],
              fixed=sha(src/"clones.jsonl"),first_read=sha(src/"results.jsonl"))
    out=dest/"protocol.json"
    if out.exists():assert read(out)==meta
    else:dump(out,meta)
    rows=[]
    for r in audio:
        path=src/r["audio"]
        assert path.resolve().is_relative_to(src) and sha(path)==r["audio_sha256"]
        rec=dest/"rows"/(r["key"]+".json")
        if not rec.exists():
            t=time.perf_counter()
            begin=now()
            prob,pred=net.decode(load_audio(path,60))
            dump(rec,dict(sha256=sha(path),key=r["key"],score=prob,pred=pred,started=begin,
                          seconds=time.perf_counter()-t))
        v=read(rec)
        assert v["key"]==r["key"] and v["sha256"]==r["audio_sha256"] and 0<=v["score"]<=1
        rows.append(v)
        print(v["key"],v["pred"],v["score"],flush=True)
    f=dest/"results.jsonl"
    if f.exists():assert read_jsonl(f)==rows
    else:write_jsonl(f,rows)
    if not (dest/"complete.json").exists():
        dump(dest/"complete.json",dict(count=len(rows),table_sha256=sha(f),protocol_sha256=sha(out),ended=now()))
if __name__=="__main__":main()
