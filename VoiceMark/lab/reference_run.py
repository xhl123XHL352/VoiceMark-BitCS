"""Execute the clipped-reference follow-up in separate resumable processes."""
import argparse,json,subprocess,sys,os,time,uuid
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"core")]
from lab.reference_alignment import STAGES,jobs,code,prior,read,now,sha

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("steps",nargs="+",choices=STAGES)
    p.add_argument("--records",type=Path,required=True)
    p.add_argument("--device",choices=("cpu","cuda","auto"),default="auto")
    p.add_argument("--threads",type=int,default=2)
    p.add_argument("--resume",action="store_true")
    a=p.parse_args()
    root=a.records.resolve();out=root/"reference";logs=out/"logs"
    if (not __debug__ or not 1<=a.threads<=16 or len(set(a.steps))!=len(a.steps)
       or any((f/"FROZEN.json").exists() for f in (out,root,*root.parents))):
        p.error("Use a new tree and unique steps with 1-16 threads.")
    TOTAL=len(jobs(root)[0])
    logs.mkdir(exist_ok=True,parents=True)
    def portable(s):
        return s.replace(str(root),"{RECORDS}").replace(str(ROOT),"{PROJECT}").replace(str(Path.home()),"{HOME}")
    for step in a.steps:
        if (out/"PAUSE").exists():raise SystemExit(75)
        base=out/step
        count=lambda:len(list((base/"rows").glob("*.json")))
        if (base/"complete.json").is_file():
            if not a.resume:p.error("Stage already complete")
            assert len(prior(base)[0])==count()==TOTAL and read(base/"protocol.json")["code"]==code()
            continue
        if base.exists() and not a.resume:p.error("Existing work found. Verify and use --resume.")
        started=now();before=count();t=time.perf_counter()
        log=logs/(step+"-"+uuid.uuid4().hex[:16]+".txt")
        cmd=["-B","-X","utf8","-u",str(ROOT/"lab/reference_alignment.py"),step,"--records",str(root),
             "--device",a.device,"--threads",str(a.threads)]
        if a.resume:cmd.append("--resume")
        print(started,step,"before",before,flush=True)
        with log.open("x",encoding="utf8",newline="\n") as f:
            child=subprocess.Popen([sys.executable,*cmd],cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                                   text=True,encoding="utf8",errors="replace",env=dict(os.environ,PYTHONUTF8="1"))
            for line in child.stdout:
                line=portable(line.rstrip())
                print(line,file=f,flush=True)
                if line and "it/s" not in line and "s/it" not in line:print(line[:250],flush=True)
            rc=child.wait()
        item=dict(stage=step,before=before,after=count(),started=started,ended=now(),seconds=time.perf_counter()-t,
                  exit=rc,command=list(map(portable,cmd)),log=log.name,sha256=sha(log),
                  worker=sha(ROOT/"lab/reference_alignment.py"),runner=sha(Path(__file__)))
        with (logs/"history.jsonl").open("a",encoding="utf8",newline="\n") as f:
            print(json.dumps(item,ensure_ascii=False),file=f)
        if rc:raise SystemExit(rc)
        assert count()==len(prior(base)[0])==TOTAL

if __name__=="__main__":main()
