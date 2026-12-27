"""Score only the generated second-round continuations with the same blind checker as v1.

Use lab/content.py source for the shared, unchanged raw recordings.
"""
from pathlib import Path
import sys,os,time,argparse
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"core")]
from lab.content import (inputs as inputs_v1,sources as baseline,track,prior,validate,distance,
                         now,read,sha,dump,setup,actual,Checker,WHISPER,EXT,ALL,lang_of,write_table)
from lab.scale_v2 import plans,PROTOCOL

def inputs(name,trials,scale,mode,limit=None):
    if mode=="source":return inputs_v1(name,trials,scale,mode,limit)
    assert mode=="generated"
    origin=scale/name/"synth"
    jobs,_=plans(name,trials,limit)
    clips,table=prior(origin)
    assert read(origin/"protocol.json")["version"]==2 and len(clips)>=len(jobs)
    if limit is None:assert len(clips)==len(jobs)
    paths=[]
    for job,clip in zip(jobs,clips):
        assert all(clip[key]==item for key,item in job.items())
        assert clip["file"]=="audio/"+track(job)+".wav"
        paths.append(dict(corpus=name,id=job["id"],speaker=job["speaker"],kind=job["kind"],
                     file=clip["file"],sha256=clip["sha256"],text=job["target_text"]))
    return origin,paths,table

def sources():
    return {**baseline(),**{s:sha(ROOT/s) for s in (*PROTOCOL,"lab/content_v2.py")}}

def run(a,checker,dev,mode,name):
    lang=lang_of(name)
    origin,jobs,table=inputs(name,a.trials,a.scale,mode,a.limit)
    base=a.out/name/mode
    meta=base/"protocol.json"
    checker.configure(lang)
    protocol=dict(version=2,corpus=name,step=mode,environment=actual(dev),count=len(jobs),
             source_table=table,code=sources(),settings=checker.cfg)
    if meta.is_file():
        if not a.resume:raise ValueError("Use --resume to reuse verified rows")
        assert read(meta)==protocol,"Different environment or source"
    else:dump(meta,protocol)
    start=now();t=time.perf_counter();fresh=0;rows=[]
    print(start,mode,name,len(jobs),dev,checker.cfg["model"],flush=True)
    for i,job in enumerate(jobs):
        if (a.out/"PAUSE").exists():raise SystemExit(75)
        file=origin/job["file"]
        assert file.resolve().is_relative_to(origin) and sha(file)==job["sha256"]
        ref=base/"rows"/(track(job)+".json")
        if not ref.exists():
            begin=now();then=time.perf_counter()
            reading=checker.process(file)
            elapsed=time.perf_counter()-then
            dump(ref,dict(**job,**reading,**distance(job["text"],reading["transcript"],lang),
                   seconds=elapsed,started=begin,ended=now()))
            fresh+=1
            if fresh in (1,5,10) or (i+1)%50==0 or i+1==len(jobs):
                print(now(),mode,name,i+1,len(jobs),round(time.perf_counter()-t,2),"s for",fresh,flush=True)
        result=read(ref)
        validate(job,result)
        rows.append(result)
    write_table(base,rows,start)
    print(now(),"Complete",mode,name,len(rows),sha(base/"results.jsonl"),flush=True)

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("step",choices=["generated"])
    ap.add_argument("sets",nargs="+",choices=ALL)
    ap.add_argument("--trials",type=Path,default=ROOT/"records/trials")
    ap.add_argument("--scale",type=Path,default=ROOT/"records/scale")
    ap.add_argument("--out",type=Path,required=True)
    ap.add_argument("--device",choices=("auto","cpu","cuda"),default="auto")
    ap.add_argument("--threads",type=int,default=2)
    ap.add_argument("--limit",type=int)
    ap.add_argument("--resume",action="store_true")
    a=ap.parse_args()
    if not __debug__ or not 1<=a.threads<=16 or a.limit is not None and a.limit<1:ap.error("Invalid arguments")
    if len(set(a.sets))!=len(a.sets):ap.error("Repeated corpus")
    for k in ("out","trials","scale"):setattr(a,k,getattr(a,k).resolve())
    if any((x/"FROZEN.json").exists() for x in (a.out,*a.out.parents)):ap.error("Use an unsealed location")
    os.environ.update(HF_HUB_OFFLINE="1",TRANSFORMERS_OFFLINE="1",NUMBA_NUM_THREADS="1")
    sys.path.extend(str(p) for p in (WHISPER,EXT/"site",EXT/"optional"))
    dev=setup(a.device,a.threads)
    checker=Checker(dev,a.threads)
    for name in a.sets:
        run(a,checker,dev,a.step,name)

if __name__=="__main__":main()

