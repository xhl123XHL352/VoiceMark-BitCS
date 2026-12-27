"""Run the second protocol for fixed F5-TTS pairs in separate synthesis and blind reading processes."""
from pathlib import Path
import os,json,sys,argparse,subprocess,uuid
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"core")]
from lab.trial import now,sha
from lab.scale_v2 import plans,prior,ALL
STAGES=("synth","read")

def main():
    if not __debug__:raise SystemExit("Do not use -O.")
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("sets",nargs="+",choices=ALL)
    ap.add_argument("--trials",type=Path,default=ROOT/"records/trials")
    ap.add_argument("--out",type=Path,required=True)
    ap.add_argument("--device",choices=("cpu","cuda","auto"),default="auto")
    ap.add_argument("--threads",type=int,default=2)
    ap.add_argument("--limit",type=int)
    ap.add_argument("--block",type=int,default=800)
    ap.add_argument("--resume",action="store_true")
    a=ap.parse_args()
    home=a.out.resolve();trials=a.trials.resolve()
    logs=home/"logs"
    if a.block<=0 or not 1<=a.threads<=32 or a.limit is not None and a.limit<1:
        ap.error("Invalid size or thread count")
    if any((x/"FROZEN.json").is_file() for x in (home,*home.parents)):ap.error("Use an unsealed --out")
    if home.exists() and any(home.iterdir()) and not a.resume:ap.error("Use a fresh directory or --resume")
    if len(set(a.sets))!=len(a.sets):ap.error("Duplicate corpus")
    logs.mkdir(exist_ok=True,parents=True)
    worker=ROOT/"lab/scale_v2.py"
    def loc(s):
        return str(s).replace(str(home),"{OUT}").replace(str(trials),"{TRIALS}").replace(str(ROOT),"{PROJECT}").replace(str(Path.home()),"{HOME}")
    for name in a.sets:
        tasks,ref=plans(name,trials,a.limit)
        for stage in STAGES:
            dst=home/name/stage
            def size():return len(list((dst/"rows").glob("*.json")))
            # With --resume, fully finished stages are still checked for consistent manifests.
            while True:
                if (home/"PAUSE").exists():raise SystemExit(75)
                n=size()
                start=now()
                path=logs/(name+"_"+stage+"_"+uuid.uuid4().hex[:12]+".txt")
                args=["-B","-X","utf8","-u",str(worker),stage,name,"--out",str(home),"--trials",str(trials),
                      "--device",a.device,"--threads",str(a.threads),"--resume"]
                if a.limit:args+=["--limit",str(a.limit)]
                if stage=="synth":args+=["--max-new",str(a.block)]
                print(start,name,stage,n,len(tasks),"before segment",flush=True)
                with path.open("x",encoding="utf8",newline="\n") as f:
                    with subprocess.Popen([sys.executable,*args],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,
                              cwd=ROOT,encoding="utf8",errors="replace",env=dict(os.environ,PYTHONUTF8="1")) as run:
                        for line in run.stdout:
                            value=loc(line.rstrip())
                            print(value,file=f,flush=True)
                            if value and not ("it/s" in value or "s/it" in value):
                                print(value[:250],flush=True)
                        code=run.wait()
                m=size()
                rec=dict(corpus=name,stage=stage,started=start,ended=now(),log=path.name,log_sha256=sha(path),
                         worker=sha(worker),runner=sha(Path(__file__)),reference=ref,
                         command=list(map(loc,args)),begin=n,completed=m,total=len(tasks),exit=code)
                with (logs/"history.jsonl").open("a",encoding="utf8",newline="\n") as f:
                    print(json.dumps(rec,separators=(",",":")),file=f)
                if code==0:
                    assert len(prior(dst)[0])==m==len(tasks)
                    break
                if code!=75 or m<=n or (home/"PAUSE").exists():raise SystemExit(code)
    print(now(),"All selected sets finished",a.sets,flush=True)

if __name__=="__main__":main()

