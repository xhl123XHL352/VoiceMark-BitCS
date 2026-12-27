"""Decode the other build's saved files. Each combination changes exactly one side.

Examples of paired readings (the source WAV stays unchanged):
- CPU encoder + CPU reader in records/mechanism and GPU reader here
- GPU encoder + GPU reader in records/crossdevice and CPU reader here
"""
from pathlib import Path
import sys,argparse,json,time
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"core")]
from studio.environment import setup,ASSETS,actual
from vmkit.common import digest,read_jsonl,dump,write_jsonl
from lab.trial import read,now

def recordings(records,group):
    loc=records/group
    vals=read_jsonl(loc/"results.jsonl")
    log=read(loc/"complete.json")
    proto=read(loc/"protocol.json")
    assert digest(loc/"results.jsonl")==log["table_sha256"] and digest(loc/"protocol.json")==log["protocol_sha256"]
    direct=group.endswith("/open")
    rows=[]
    for r in vals:
        for t in r["traces" if direct else "conditions"]:
            rows.append(dict(id=r["id"],kind=t["kind"] if direct else t["policy"],
                       file=(Path(group)/t["file"]).as_posix(),sha256=t["file_sha256"] if direct else t["sha256"],
                       source_score=t["score"],source_pred=t["pred"],truth=t["truth"]))
    assert len(rows)==(1920 if direct else 396)
    return proto["environment"],log["table_sha256"],rows

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--device",choices=("cpu","cuda"),required=True)
    ap.add_argument("--source",choices=("mechanism","crossdevice","cpu/open","trials/open"),required=True)
    ap.add_argument("--records",type=Path,default=ROOT/"records")
    ap.add_argument("--out",type=Path,required=True)
    ap.add_argument("--resume",action="store_true")
    a=ap.parse_args()
    if not __debug__:raise SystemExit("Do not run with -O")
    src,table,rows=recordings(a.records,a.source)
    dest=a.out.resolve()
    if src["device"]==a.device:ap.error("Use the other device for this control")
    if (dest/"FROZEN.json").exists() or (dest.parent/"FROZEN.json").exists():ap.error("Choose an empty --out")
    dev=setup(a.device,2)
    from studio.replica import Replica
    from vmkit.model import VoiceMark,load_audio
    net=VoiceMark(ASSETS,dev,2)
    reader=Replica(net)
    ck=dict(source=a.source,count=len(rows),synth=src,decode=actual(dev),table=table,
            script=digest(Path(__file__)),reader=digest(ROOT/"studio/replica.py"),revision=net.lock["revision"])
    proto=dest/"protocol.json"
    if proto.exists():
        if not a.resume or read(proto)!=ck:raise ValueError("Run parameters changed or directory in use")
    else:dump(proto,ck)
    f=dest/"results.jsonl"
    done=read_jsonl(f) if f.is_file() else []
    with f.open("a",encoding="utf-8",newline="\n") as fp:
        for i,item in enumerate(rows):
            path=a.records/item["file"]
            assert digest(path)==item["sha256"]
            if i<len(done):
                assert all(done[i][k]==v for k,v in item.items())
                continue
            t=time.perf_counter()
            started=now()
            sc,msg,frames,_=reader.decode(load_audio(path))
            out=dict(**item,started=started,seconds=time.perf_counter()-t,pred=msg,score=sc,
                     score_delta=abs(sc-item["source_score"]),same_pred=msg==item["source_pred"],
                     same_gate=(sc>=.01)==(item["source_score"]>=.01),frames=len(frames))
            print(json.dumps(out,separators=(",",":"),allow_nan=False),file=fp,flush=True)
            if i in (0,4) or (i+1)%50==0 or i==len(rows)-1:print(now(),i+1,len(rows),item["id"],flush=True)
            if (dest/"PAUSE").is_file():raise SystemExit(75)
    data=read_jsonl(f)
    assert len(data)==len(rows)
    record=dict(count=len(data),same_pred=sum(r["same_pred"] for r in data),same_gate=sum(r["same_gate"] for r in data),
         max_score_delta=max(r["score_delta"] for r in data),protocol_sha256=digest(proto),table_sha256=digest(f),end=now())
    dump(dest/"complete.json",record)
    print(record,flush=True)
if __name__=="__main__":main()
