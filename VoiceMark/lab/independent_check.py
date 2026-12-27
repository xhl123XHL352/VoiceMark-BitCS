"""Repeat inference from raw speech with the workbench's reimplemented writer and reader.

The trial directories contain the original network's observations. Read predictions only
for comparison after decoding. Keep device disagreements and small numeric differences.
"""
from pathlib import Path
from collections import Counter
import sys,os,json,argparse,time,math,hashlib
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"core")]
from lab.trial import SETS,DIRECT,NEW,manifest,now,sha,read
from studio.environment import setup,actual,ASSETS

def safe(top,name):
    p=(top/name).resolve()
    if not p.is_relative_to(top.resolve()):raise ValueError("Unexpected recording path")
    return p

def run(name,a,replica,net):
    from studio.signal import parse,pcm,sha as raw_hash
    from vmkit.common import read_jsonl,dump
    from studio.decision import votes
    import numpy as np
    base=a.records/"trials"/name
    table=base/"results.jsonl"
    meta=read(base/"complete.json")
    assert sha(table)==meta["table_sha256"] and sha(base/"protocol.json")==meta["protocol_sha256"]
    upstream=read(base/"protocol.json")
    refs=read_jsonl(table)
    inputs=manifest(name)
    assert len(inputs)==len(refs)==meta["count"]
    assert net.lock["revision"]==upstream["model_revision"]
    expect=["clean","marked"] if name in DIRECT else ["clean","unknown","registered"]
    if name in NEW:expect=expect+["opus_"+x for x in expect]
    assert expect==upstream["trace_order"]
    total=min(len(inputs),a.limit) if a.limit else len(inputs)
    out=a.out/name
    p=out/"protocol.json"
    proof=dict(version=1,corpus=name,inputs=total,reference_table=sha(table),reference_protocol=sha(base/"protocol.json"),
               trace_order=expect,device=actual(replica.device),weights=net.lock["revision"],
               implementation="studio.replica.Replica",actual_input="original corpora -> first channel 16 kHz PCM16",
               files={f.relative_to(ROOT).as_posix():sha(f) for f in (Path(__file__).resolve(),ROOT/"studio/signal.py",
                     ROOT/"studio/replica.py",ROOT/"studio/decision.py",ROOT/"studio/environment.py",ROOT/"lab/trial.py")})
    if p.exists():
        if not a.resume or read(p)!=proof:raise ValueError("Choose a new --out or resume an identical configuration.")
    else:dump(p,proof)
    interim=out/"results.part"
    dest=out/"results.jsonl"
    if dest.exists():
        assert sha(dest)==read(out/"complete.json")["table_sha256"]
        print("Verified existing",name,flush=True)
        return
    prior=read_jsonl(interim) if interim.exists() else []
    if prior:assert a.resume
    t=time.perf_counter()
    with interim.open("a",encoding="utf8",newline="\n") as f:
        for idx,s in enumerate(inputs[:total]):
            uid=s["id"]
            target=refs[idx]
            assert target["id"]==uid and s["input_sha256"]==target["input_sha256"]
            if idx<len(prior):
                assert uid==prior[idx]["id"] and len(prior[idx]["checks"])==len(expect)
                continue
            assert [x["kind"] for x in target["traces"]]==expect
            data=safe(ROOT/"dataset",s["audio"]).read_bytes()
            assert raw_hash(data)==s["input_sha256"]
            start=time.perf_counter()
            row=dict(id=uid,index=idx,started=now(),input_sha256=raw_hash(data),checks=[])
            x,wav,_=parse(data)
            row["clean_sha256"]=raw_hash(wav)
            row["same_clean"]=row["clean_sha256"]==target["traces"][0]["file_sha256"]
            for ref in target["traces"]:
                kind=ref["kind"]
                file=safe(base,ref["file"])
                b=file.read_bytes()
                assert raw_hash(b)==ref["file_sha256"]
                y,_,_=parse(b)
                # Blind re-read of precisely the WAV counted in the experiment.
                score,pred,frames,logits=replica.decode(y)
                assert len(pred)==16 and math.isfinite(score) and 0<=score<=1
                assert len(y)==ref["samples"]
                trial=dict(kind=kind,file_sha256=raw_hash(b),pred=pred,score=score,frames=len(frames),
                           score_delta=abs(score-ref["score"]),bit_difference=(int(pred,2)^int(ref["pred"],2)).bit_count(),
                           same_gate=(score>=.01)==(ref["score"]>=.01))
                if name not in DIRECT:
                    old=votes(ref["score"],ref["pred"])
                    new=votes(score,pred)
                    trial.update(same_demo=new["demo"]==old["demo"],same_bit2=new["bit2"]==old["bit2"])
                if kind in ("marked","unknown","registered"):
                    code=s["watermark"] if name in DIRECT else s[kind]
                    assert code==ref["truth"]
                    z,newbytes=pcm(replica.embed(x,code))
                    assert len(z)==len(y)
                    h=raw_hash(newbytes)
                    sc,pd=(score,pred) if h==trial["file_sha256"] else replica.decode(z)[:2]
                    trial.update(generated_sha256=h,same_wav=h==ref["file_sha256"],
                                 pcm_max_abs_error=float(np.abs(z-y).max()),own_score=sc,own_pred=pd)
                row["checks"].append(trial)
            row["seconds"]=time.perf_counter()-start
            print(json.dumps(row,separators=(",",":"),allow_nan=False),file=f,flush=True)
            if idx in (0,4,19) or (idx+1)%100==0 or idx==total-1:
                print(now(),name,idx+1,total,round(time.perf_counter()-t,1),"s",flush=True)
            if (a.out/"PAUSE").exists():raise SystemExit(75)
    interim.replace(dest)
    rows=read_jsonl(dest)
    assert len(rows)==total
    traces=[t for r in rows for t in r["checks"]]
    writes=[t for t in traces if "same_wav" in t]
    assert len(traces)==total*len(expect)
    ins=dict(inputs=total,reads=len(traces),writes=len(writes),same_clean=sum(r["same_clean"] for r in rows),
             same_payload=sum(t["bit_difference"]==0 for t in traces),same_gate=sum(t["same_gate"] for t in traces),
             same_wav=sum(t["same_wav"] for t in writes),max_wave_delta=max(t["pcm_max_abs_error"] for t in writes),
             max_score_delta=max(t["score_delta"] for t in traces),bit_differences=sum(t["bit_difference"] for t in traces),
             protocol_sha256=sha(p),table_sha256=sha(dest),finished=now())
    if name not in DIRECT:
        ins.update(same_demo=sum(t["same_demo"] for t in traces),same_bit2=sum(t["same_bit2"] for t in traces))
    dump(out/"complete.json",ins)
    print("Complete",name,ins,flush=True)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("sets",choices=SETS,nargs="+")
    p.add_argument("--records",type=Path,default=ROOT/"records")
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--device",choices=("auto","cpu","cuda"),default="auto")
    p.add_argument("--limit",type=int)
    p.add_argument("--resume",action="store_true")
    a=p.parse_args()
    if not __debug__ or a.limit is not None and a.limit<1:p.error("Use ordinary Python with positive --limit")
    a.out=a.out.resolve()
    if any((f/"FROZEN.json").exists() for f in [a.out,a.out.parent]):p.error("Sealed release. Choose a new directory.")
    device=setup(a.device,3)
    from vmkit.model import VoiceMark
    from studio.replica import Replica
    net=VoiceMark(ASSETS,device,3)
    r=Replica(net)
    for k in a.sets:run(k,a,r,net)
if __name__=="__main__":main()
