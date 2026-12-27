"""Second, sentence-formatted F5 run. Retain the original engine and the v1 records."""
from pathlib import Path
import sys,math,time,json,tempfile,argparse
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"core")]
from lab.scale import (ALL,NEW,plans as raw_plans,prior,track,configure,Synth,Reader,
                       verify_wave,verify_read,actual,setup,read,dump,now,sha)
from lab.content import tokens
from sentence_case import norm

CHANGED=("libri","dev-clean","dev-other")
PROTOCOL=("lab/scale_plan_v2.json","lab/scale_v2.py","lab/scale.py","lab/content.py",
          "core/sentence_case.py")

def plans(name,trials,limit):
    tasks,original=raw_plans(name,trials,limit)
    if name in CHANGED:
        for row in tasks:
            for k in ("ref_text","target_text"):
                text=row[k]
                assert text.isupper(),(name,row["id"],text)
                after=norm(text)
                assert tokens(text,"en")==tokens(after,"en") and after!=text,row["id"]
                row[k]=after
    return tasks,original

def run(a,model,dev,name):
    synth=a.stage=="synth"
    jobs,h=plans(name,a.trials,a.limit)
    here=a.out/name
    base=here/"synth"
    home=here/a.stage
    origin=home/"protocol.json"
    upstream=None
    if not synth:
        audio,upstream=prior(base)
        assert len(audio)==len(jobs)
    srcs=[ROOT/v for v in PROTOCOL]+[ROOT/"lab/trial.py",ROOT/"studio/environment.py",ROOT/"lab/scale_plan.json",ROOT/"lab"/(name+".jsonl")]
    if name in NEW:srcs.extend((ROOT/"lab/clone_text.py",ROOT/"lab/clone_text.jsonl"))
    spec=dict(version=2,sentence_case=name in CHANGED,name=name,stage=a.stage,direct_reference=h,source_table=upstream,
              count=len(jobs),environment=actual(dev),settings=model.spec,
              files={p.relative_to(ROOT).as_posix():sha(p) for p in srcs})
    if origin.exists():
        if not a.resume or read(origin)!=spec:raise ValueError(f"Changed settings for {name} or existing output")
    else:dump(origin,spec)
    start=now();t0=time.perf_counter();fresh=0
    print(start,name,a.stage,len(jobs),dev,flush=True)
    rows=[]
    for i,job in enumerate(jobs):
        if (a.out/"PAUSE").is_file():raise SystemExit(75)
        meta=home/"rows"/(track(job)+".json")
        if not synth:verify_wave(base,job,audio[i])
        if meta.exists():
            if not a.resume:raise ValueError("Resume switch required")
            result=read(meta)
        else:
            if synth:
                result=model.generate(a.trials/name,base,job)
            else:
                signal=audio[i]
                result=model.detect(base,signal["file"])
                for key in ("id","index","corpus","speaker","kind","file","sha256"):
                    result[key]=signal[key]
            dump(meta,result)
            fresh+=1
            if fresh in (1,2,5,10) or fresh%25==0 or i+1==len(jobs):
                print(now(),name,a.stage,i+1,len(jobs),track(job),round(time.perf_counter()-t0,2),"s for",fresh,flush=True)
            if a.max_new is not None:
                a.max_new-=1
                if not a.max_new and i+1<len(jobs):
                    print("Segment complete. Use --resume to continue.",flush=True)
                    raise SystemExit(75)
        if synth:verify_wave(base,job,result)
        else:verify_read(job,audio[i],result)
        rows.append(result)
    for job,row in zip(jobs,rows):
        assert read(home/"rows"/(track(job)+".json"))==row
    complete=home/"complete.json";table=home/"results.jsonl"
    if complete.exists():
        assert prior(home)[0]==rows
    else:
        tmp=table.with_suffix(".part")
        with tmp.open("w",encoding="utf-8",newline="\n") as f:
            for x in rows:print(json.dumps(x,ensure_ascii=False,separators=(",",":"),allow_nan=False),file=f)
        tmp.replace(table)
        dump(complete,dict(count=len(rows),protocol_sha256=sha(origin),table_sha256=sha(table),
                           invocation_started=start,invocation_count=fresh,ended=now()))
    print(now(),"Complete",name,a.stage,len(rows),sha(table),flush=True)

def main():
    if not __debug__:raise SystemExit("Please disable -O")
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("stage",choices=("synth","read"))
    ap.add_argument("sets",nargs="+",choices=ALL)
    ap.add_argument("--trials",type=Path,default=ROOT/"records/trials")
    ap.add_argument("--out",type=Path,required=True)
    ap.add_argument("--device",choices=("cpu","cuda","auto"),default="auto")
    ap.add_argument("--threads",type=int,default=2)
    ap.add_argument("--limit",type=int,help="Restrict the protocol to this many utterances per set")
    ap.add_argument("--max-new",type=int,help="Stop cleanly after a block of records without changing the protocol")
    ap.add_argument("--resume",action="store_true")
    a=ap.parse_args()
    a.trials=a.trials.resolve()
    a.out=a.out.resolve()
    if (a.limit is not None and a.limit<1) or (a.max_new is not None and a.max_new<1) or not 1<=a.threads<=32:
        ap.error("Invalid batch or thread count")
    if any((x/"FROZEN.json").is_file() for x in (a.out,*a.out.parents)):
        ap.error("Choose a separate unsealed output")
    if (a.out/"PAUSE").exists():raise SystemExit(75)
    with tempfile.TemporaryDirectory(prefix="vm-scale-") as tmp:
        dev=configure(Path(tmp),a.device,a.threads) if a.stage=="synth" else setup(a.device,a.threads)
        model=Synth(dev) if a.stage=="synth" else Reader(dev,a.threads)
        print(actual(dev),flush=True)
        for name in a.sets:
            if a.max_new==0:raise SystemExit(75)
            run(a,model,dev,name)

if __name__=="__main__":main()

