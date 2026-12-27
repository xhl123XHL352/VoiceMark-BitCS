"""Re-read saved WAVs with all four 16-class weight vectors. No label or truth enters decoding."""
import argparse,datetime,hashlib,json,math,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from studio.environment import setup,actual,ASSETS

def read(f):return json.loads(f.read_text(encoding="utf8"))
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def now():return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds")

PLAN=ROOT/"lab/support_plan.json"
ARMS=read(PLAN)["arms"]
CHUNK=100

def need(ok,why):
    if not ok:raise ValueError("分类权重复验校验失败 "+str(why))

def encoded(x):
    return json.dumps(x,ensure_ascii=False,allow_nan=False,separators=(",",":"))+"\n"

def atomic(f,text):
    need(not f.exists(),f)
    p=f.with_suffix(f.suffix+".writing")
    p.write_text(text,encoding="utf8",newline="")
    p.replace(f)

def inputs(records,name):
    f5=name.startswith("f5-")
    if f5:
        root=records/"scale"/name[3:]
        src,wavs=root/"read",root/"synth"
    else:
        src=wavs=records/name if name=="registry100" else records/"trials"/name
    table=src/"results.jsonl"
    h=sha(table)
    need(h==read(src/"complete.json")["table_sha256"],name)
    listing=[]
    for r in map(json.loads,table.read_text(encoding="utf8").splitlines()):
        for x in ([r] if f5 else r["traces"]):
            chain="f5" if f5 else "opus" if x["kind"].startswith("opus_") else "raw"
            kind=x["kind"].removeprefix("opus_")
            need(kind in ("clean","unknown","registered"),kind)
            fn=wavs/x["file"]
            need(fn.resolve().is_relative_to(wavs.resolve()),fn)
            listing.append(dict(id=r["id"],kind=kind,chain=chain,file=fn.relative_to(records).as_posix(),
                                sha256=x["sha256" if f5 else "file_sha256"]))
    need(len(listing)==len({(x["id"],x["kind"],x["chain"]) for x in listing})==ARMS[name],name)
    return listing,dict(file=table.relative_to(records).as_posix(),sha256=h)

def files():
    return {f:sha(ROOT/f) for f in ("lab/support_plan.json","lab/support_read.py","studio/support.py",
            "studio/replica.py","studio/environment.py","studio/registry.py","studio/labels.json",
            "studio/decision.py","samples/registry100.json","core/vmkit/model.py")}

def detect(model,wav,rate):
    import torch,numpy as np,soundfile as sf,torchaudio
    begin=now()
    start=time.perf_counter()
    x,sr=sf.read(wav,dtype="float32",always_2d=True)
    need(sr==rate and x.shape[1]==1 and len(x)>0 and np.isfinite(x).all(),wav)
    signal=x[:,0]
    if sr!=16000:
        signal=torchaudio.functional.resample(torch.from_numpy(signal),sr,16000).numpy()
    score,pred,frames,logits=model.decode(np.ascontiguousarray(signal))
    values=torch.from_numpy(logits).softmax(-1).tolist()
    need(0<=score<=1 and len(values)==4 and all(len(v)==16 for v in values),wav)
    return dict(started=begin,seconds=time.perf_counter()-start,samples=len(signal),pred=pred,score=score,
                frame_scores=frames.tolist(),weights=values)

def material(folder,part,rows):
    path=folder/("part-%04d.jsonl"%part)
    signals=list(map(json.loads,path.read_text(encoding="utf8").splitlines()))
    need(len(signals)==len(rows),path)
    for x,y in zip(signals,rows):
        need(all(x[k]==v for k,v in y.items()),path)
    return dict(part=part,file=path.name,count=len(rows),sha256=sha(path)),signals

def run(model,settings,a,name):
    listing,source=inputs(a.records,name)
    folder=a.out/name
    folder.mkdir(parents=True,exist_ok=True)
    protocol=dict(arm=name,version=1,count=len(listing),reader=settings,files=files(),source=source,
                  loader="mono PCM WAV, 24 kHz F5 resampled to 16 kHz using torchaudio, no crop",
                  inputs_sha256=hashlib.sha256(encoded(listing).encode("utf8")).hexdigest(),block=CHUNK)
    plan=folder/"protocol.json"
    if plan.exists():need(a.resume and read(plan)==protocol,plan)
    else:atomic(plan,encoded(protocol))
    before=time.perf_counter()
    log=[]
    for part,i in enumerate(range(0,len(listing),CHUNK)):
        if (a.out/"PAUSE").exists():raise SystemExit(75)
        lines=listing[i:i+CHUNK]
        path=folder/("part-%04d.jsonl"%part)
        buffer=[]
        fresh=not path.exists()
        for item in lines:
            wave=a.records/item["file"]
            need(sha(wave)==item["sha256"],wave)
            if fresh:
                result=detect(model,wave,24000 if item["chain"]=="f5" else 16000)
                buffer.append(encoded(dict(**item,**result)))
        if fresh:atomic(path,"".join(buffer))
        info,signals=material(folder,part,lines)
        log.append(info)
        print(now(),name,i+len(lines),len(listing),"new" if fresh else "verified",
              round(time.perf_counter()-before,2),"s",flush=True)
    summary=dict(count=len(listing),parts=log,protocol_sha256=sha(plan))
    end=folder/"complete.json"
    if end.exists():
        saved=read(end)
        need(all(saved[k]==v for k,v in summary.items()),end)
    else:atomic(end,encoded(dict(**summary,ended=now())))
    print("Complete",name,len(listing),sha(end),flush=True)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("sets",nargs="+",choices=tuple(ARMS))
    p.add_argument("--records",type=Path,default=ROOT/"records")
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--resume",action="store_true")
    p.add_argument("--device",choices=["auto","cpu","cuda"],default="auto")
    p.add_argument("--threads",type=int,default=2)
    a=p.parse_args()
    a.records=a.records.resolve()
    a.out=a.out.resolve()
    if not 1<=a.threads<=32 or len(set(a.sets))!=len(a.sets):p.error("Invalid thread count or repeated set")
    if any((p/"FROZEN.json").exists() for p in (a.out,*a.out.parents)):p.error("Choose an unsealed output path")
    dev=setup(a.device,a.threads)
    from vmkit.model import VoiceMark
    from studio.replica import Replica
    origin=VoiceMark(ASSETS,dev,a.threads)
    model=Replica(origin)
    meta=dict(environment=actual(dev),revision=origin.lock["revision"],
              weights={v["path"]:v["sha256"] for v in origin.lock["files"] if v["path"].endswith((".pth",".pt"))})
    print(meta,flush=True)
    for name in a.sets:run(model,meta,a,name)

if __name__=="__main__":main()
