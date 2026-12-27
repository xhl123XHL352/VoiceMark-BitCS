"""Post-hoc independent English transcription with the multilingual Whisper base model."""
from pathlib import Path
import sys,os,argparse,json,time,math
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"core")]
from lab.content import WHISPER,WEIGHTS,EXT,setup,actual,read,sha,now,read_jsonl
from vmkit.common import dump
PLAN=ROOT/"lab/second_asr_plan.json"
ARMS=read(PLAN)["included"]
SUITE=("f5_8","cosy8","mask8","sentences/f5_8","sentences/cosy8")
MODEL,DIGEST=WEIGHTS["zh"]  # multilingual base.pt, forced to English here
PARAMS=dict(language="en",task="transcribe",temperature=0.0,condition_on_previous_text=False,fp16=False)

def sources():
    files=[Path(__file__).resolve(),PLAN,ROOT/"lab/content.py",ROOT/"studio/environment.py",
           *sorted((WHISPER/"whisper").glob("*.py"))]
    return {f.relative_to(ROOT).as_posix():sha(f) for f in files}

def jobs(records,arm):
    assert arm in ARMS
    tables={}
    queue=[]
    def add(base,path,h):
        p=base/path
        assert p.suffix.lower()==".wav" and p.resolve().is_relative_to(base.resolve())
        queue.append(dict(item=len(queue)+1,file=p.relative_to(records).as_posix(),sha256=h))
    if arm=="suite":
        for tag in SUITE:
            home=records/"suite"/tag
            table=home/"clones.jsonl"
            tables[table.relative_to(records).as_posix()]=sha(table)
            rows=read_jsonl(table)
            assert len(rows)==16
            for row in rows:add(home,row["audio"],row["audio_sha256"])
    else:
        old=arm.startswith("upper-")
        name=arm.replace("upper-","dev-")
        home=(records/"uppercase" if old else records)/"scale"/name/"synth"
        table=home/"results.jsonl"
        h=sha(table)
        assert read(home/"complete.json")["table_sha256"]==h
        assert read(home/"protocol.json")["version"]==(1 if old else 2)
        tables[table.relative_to(records).as_posix()]=h
        for row in read_jsonl(table):add(home,row["file"],row["sha256"])
    assert len(queue)==ARMS[arm]==len({v["file"] for v in queue})
    return queue,tables

def valid(r,job):
    assert all(r[k]==v for k,v in job.items())
    assert r["started"]<=r["ended"] and math.isfinite(r["seconds"]) and r["seconds"]>0
    assert r["sample_rate"] in (16000,22050,24000) and r["frames"]>0
    sr=r["sample_rate"]
    assert r["samples_16k"]==(r["frames"]*16000+sr-1)//sr
    assert isinstance(r["transcript"],str) and r["tokens"]>=0

def recognize(net,path):
    import numpy as np,soundfile as sf,torch,torchaudio
    x,sr=sf.read(path,dtype="float32",always_2d=True)
    assert sr in (16000,22050,24000) and x.shape[1]==1 and np.isfinite(x).all()
    audio=torch.from_numpy(x[:,0])
    if sr!=16000:audio=torchaudio.functional.resample(audio,sr,16000)
    with torch.no_grad():
        hyp=net.transcribe(audio,verbose=None,**PARAMS)
    return dict(sample_rate=sr,frames=len(x),samples_16k=len(audio),transcript=hyp["text"].strip(),
                tokens=sum(len(s["tokens"]) for s in hyp["segments"]))

def run(a,arm,env,net,version):
    queue,tables=jobs(a.records,arm)
    root=a.records/"second_asr"/arm
    config=root/"protocol.json"
    proto=dict(arm=arm,n=len(queue),tables=tables,code=sources(),environment=env,whisper=version,
               model=MODEL,weights=DIGEST,settings=PARAMS)
    if config.exists():
        if not a.resume:raise ValueError("Existing measurements. Use --resume to verify and continue.")
        assert read(config)==proto,"Source or environment changed"
    else:dump(config,proto)
    start=now();clock=time.perf_counter();fresh=0
    print(start,arm,len(queue),env["device"],MODEL,flush=True)
    output=[]
    for job in queue:
        if (root.parent/"PAUSE").is_file():raise SystemExit(75)
        src=a.records/job["file"]
        assert src.resolve().is_relative_to(a.records) and sha(src)==job["sha256"]
        item=root/"rows"/f"{job['item']:05}.json"
        if not item.exists():
            t=time.perf_counter()
            first=now()
            result=recognize(net,src)
            value=dict(**job,**result,seconds=time.perf_counter()-t,started=first,ended=now())
            valid(value,job)
            dump(item,value)
            fresh+=1
            if fresh in (1,5,10) or job["item"]%100==0 or job["item"]==len(queue):
                print(now(),arm,job["item"],len(queue),"new",fresh,round(time.perf_counter()-clock,2),"s",flush=True)
        record=read(item)
        valid(record,job)
        output.append(record)
    table=root/"results.jsonl"
    mark=root/"complete.json"
    if table.exists():assert read_jsonl(table)==output
    else:
        tmp=table.with_suffix(".part")
        with tmp.open("w",encoding="utf8",newline="\n") as f:
            for row in output:print(json.dumps(row,ensure_ascii=False,allow_nan=False),file=f)
        tmp.rename(table)
    done=dict(count=len(output),protocol_sha256=sha(config),table_sha256=sha(table))
    if not mark.exists():dump(mark,dict(**done,started=start,ended=now()))
    assert all(read(mark)[k]==v for k,v in done.items())
    print(now(),"Complete",arm,len(output),done["table_sha256"],flush=True)

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("arms",choices=tuple(ARMS),nargs="+")
    ap.add_argument("--records",type=Path,required=True)
    ap.add_argument("--device",choices=("cpu","auto","cuda"),default="auto")
    ap.add_argument("--threads",type=int,default=2)
    ap.add_argument("--resume",action="store_true")
    a=ap.parse_args()
    a.records=a.records.resolve()
    if not __debug__ or not 1<=a.threads<=32 or len(set(a.arms))!=len(a.arms):ap.error("Invalid arguments")
    if any((p/"FROZEN.json").exists() for p in (a.records,*a.records.parents)):ap.error("Use a new experiment tree.")
    if (a.records/"second_asr/PAUSE").is_file():raise SystemExit(75)
    os.environ.update(HF_HUB_OFFLINE="1",TRANSFORMERS_OFFLINE="1",NUMBA_NUM_THREADS="1")
    sys.path.insert(0,str(WHISPER))
    sys.path.extend(str(p) for p in (EXT/"site",EXT/"optional"))
    device=setup(a.device,a.threads)
    import whisper
    assert whisper.__version__=="20240930" and Path(whisper.__file__).resolve().is_relative_to(WHISPER)
    assert MODEL=="base.pt" and sha(EXT/MODEL)==DIGEST
    net=whisper.load_model(str(EXT/MODEL),device=device).eval()
    for arm in a.arms:run(a,arm,actual(device),net,whisper.__version__)

if __name__=="__main__":main()
