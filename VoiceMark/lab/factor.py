"""Three-factor English F5 input experiment. Run each stage in a separate process."""
from pathlib import Path
import argparse,hashlib,sys,tempfile,time
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"core")]
from lab.trial import now,sha,manifest,read
from lab.scale import Synth,Reader,prior,plans,configure,verify_wave,verify_read,track,actual
from lab.content import Checker,tokens,distance,validate,sources,write_table
from vmkit.common import dump

CORPORA=("dev-clean","dev-other")
CODES=tuple(f"{i:03b}" for i in range(8))
TOTAL=73*8
STAGES=("synth","read","speech")
def order(uid,key):
    return hashlib.sha256(("vm-factor-v1:"+uid+":"+key).encode()).hexdigest()

def jobs(root):
    all_tasks=[];direct={};seen=set()
    for name in CORPORA:
        tasks,direct[name]=plans(name,root/"trials",None)
        inputs=manifest(name)
        for task in tasks:
            sp=task["speaker"]
            if task["kind"]!="registered" or sp in seen:continue
            seen.add(sp)
            uid=task["id"]
            assert inputs[task["index"]]["id"]==uid
            ref=task["ref_text"];target=task["target_text"]
            assert all(x.isupper() and x[-1].isalpha() for x in (ref,target))
            for key in sorted(CODES,key=lambda k:order(uid,k)):
                a,b,c=key
                r=(ref.capitalize() if a=="1" else ref)+"."
                s=(target.capitalize() if b=="1" else target)+("." if c=="1" else "")
                assert tokens(r,"en")==tokens(ref,"en") and tokens(s,"en")==tokens(target,"en")
                all_tasks.append(dict(task,kind="f"+key,condition=key,ref_text=r,target_text=s))
    assert len(all_tasks)==len({track(v) for v in all_tasks})==TOTAL
    return all_tasks,direct

def code():
    return dict(sources(),**{s:sha(ROOT/s) for s in ("lab/factor.py","lab/factor_run.py","lab/factor_plan.json","studio/replica.py")})

def reader_task(task,clip):
    return dict(**{k:task[k] for k in ("id","kind","corpus","index","speaker","condition")},
                file=clip["file"],sha256=clip["sha256"])

def check(step,task,clip,result,base,full):
    if step=="synth":
        assert all(result[k]==v for k,v in task.items())
        assert result["file"]=="audio/"+track(task)+".wav"
        if full:verify_wave(base,task,result)
    else:
        item=reader_task(task,clip)
        assert all(result[k]==v for k,v in item.items())
        if step=="read":verify_read(task,clip,result)
        else:
            validate(dict(item,text=task["target_text"]),result)
            assert result["samples"]==(clip["frames"]*2+2)//3
    assert result["seconds"]>0 and result["started"]<=result["ended"]

def measure(step,task,clip,base,root,net):
    if step=="synth":
        return net.generate(root/"trials"/task["corpus"],base,task)
    path=base/clip["file"]
    assert path.resolve().is_relative_to(base) and sha(path)==clip["sha256"]
    item=reader_task(task,clip)
    if step=="read":return dict(item,**net.detect(base,clip["file"]))
    start=now();t=time.perf_counter()
    # The reference text never enters the transcriber or the voice comparator.
    heard=net.process(path)
    elapsed=time.perf_counter()-t
    return dict(item,**heard,started=start,ended=now(),seconds=elapsed,text=task["target_text"],
                **distance(task["target_text"],heard["transcript"],"en"))

def run(root,step,dev,threads,resume):
    home=root/"factor";folder=home/step;base=home/"synth";meta=folder/"protocol.json"
    todo,direct=jobs(root)
    if step=="synth":
        clips=[None]*len(todo);table=None
        net=Synth(dev);settings=net.spec
    else:
        clips,table=prior(base)
        assert len(clips)==len(todo)
        for task,clip in zip(todo,clips):check("synth",task,None,clip,base,True)
        if step=="read":
            net=Reader(dev,threads);settings=net.spec
        else:
            net=Checker(dev,threads)
            net.configure("en");settings=net.cfg
    params=dict(stage=step,version=1,direct=direct,code=code(),upstream=table,count=len(todo),
                settings=settings,environment=actual(dev))
    if meta.exists():
        if not resume or read(meta)!=params:raise ValueError("Run changed or --resume missing")
    else:dump(meta,params)
    start=now();begin=time.perf_counter();out=[]
    for pos,(task,clip) in enumerate(zip(todo,clips),1):
        if (home/"PAUSE").exists():raise SystemExit(75)
        p=folder/"rows"/(track(task)+".json")
        if not p.exists():dump(p,measure(step,task,clip,base,root,net))
        result=read(p)
        check(step,task,clip,result,base,True)
        out.append(result)
        if pos in (1,4,8,TOTAL) or pos%40==0:
            print(now(),step,pos,TOTAL,track(task),round(time.perf_counter()-begin,2),flush=True)
    write_table(folder,out,start)
    print(now(),"Complete",step,len(out),prior(folder)[1],flush=True)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage",choices=STAGES)
    p.add_argument("--records",type=Path,required=True)
    p.add_argument("--device",choices=("auto","cpu","cuda"),default="auto")
    p.add_argument("--threads",type=int,default=2)
    p.add_argument("--resume",action="store_true")
    a=p.parse_args()
    root=a.records.resolve()
    if not __debug__ or not 1<=a.threads<=16 or any((f/"FROZEN.json").exists() for f in (root/"factor",root,*root.parents)):
        p.error("Choose a new measurement tree, 1-16 threads, and standard Python.")
    with tempfile.TemporaryDirectory(prefix="vm-factor-") as tmp:
        # Prefer the same pinned ASR source used by both primary rounds.
        if a.stage=="speech":
            from lab.content import WHISPER
            sys.path.insert(0,str(WHISPER))
        dev=configure(Path(tmp),a.device,a.threads)
        run(root,a.stage,dev,a.threads,a.resume)
if __name__=="__main__":main()
