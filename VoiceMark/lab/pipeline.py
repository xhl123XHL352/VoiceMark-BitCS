"""Fresh, paired voice cloning, editing, objective and blind-listening materials."""
from pathlib import Path
import sys,os,argparse,json,datetime as dt,subprocess,time,hashlib

ROOT=Path(__file__).resolve().parents[1]
CORE=ROOT/"core"
EXT=ROOT/"labpack"
VM=CORE/"assets/voicemark"
WEIGHTS=EXT/"voice"
EXTRA=EXT/"extra"
WORKER=ROOT/"lab/stage.py"

def now():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="milliseconds")

def digest(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()

class Series:
    def __init__(self,out):
        self.root=Path(out).resolve()
        if (self.root/"FROZEN.json").exists():
            raise SystemExit("This run is sealed. Choose a fresh --out directory.")
        self.root.mkdir(exist_ok=True,parents=True)
        (self.root/"logs").mkdir(exist_ok=True)
        self.base=self.root/"libri32"
        self.edits=self.root/"edits8"

    def one(self,group,step,*args):
        cmd=[sys.executable,"-B","-X","utf8","-u",str(WORKER),group,step,*map(str,args)]
        def portable(msg):
            return msg.replace(str(self.root),"{OUT}").replace(str(ROOT),"{PROJECT}").replace(str(Path.home()),"{HOME}")
        start=now()
        log=self.root/"logs"/(start[:23].replace(":","").replace("-","")+"_"+step.replace(".","-")+".txt")
        record=dict(start=start,command=[portable(v) for v in cmd[1:]],step=step,group=group,
                    log=log.relative_to(self.root).as_posix(),worker_sha256=digest(WORKER))
        script=CORE/step if step.endswith(".py") else ROOT/(step.replace(".","/")+".py")
        if not script.is_file():script=CORE/(step.replace(".","/")+".py")
        record["script_sha256"]=digest(script)
        print(start," ".join(record["command"][6:]),flush=True)
        t=time.perf_counter()
        with log.open("x",encoding="utf8") as f:
            p=subprocess.Popen(cmd,cwd=CORE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,
                               encoding="utf8",errors="replace",env=dict(os.environ,PYTHONUTF8="1"))
            for line in p.stdout:
                line=portable(line.rstrip())
                print(line,file=f,flush=True)
                if line and ("it/s" not in line and "s/it" not in line):
                    print(line[:250],flush=True)
            rc=p.wait()
        record.update(end=now(),seconds=time.perf_counter()-t,exit=rc,log_sha256=digest(log))
        with (self.root/"logs"/"runs.jsonl").open("a",encoding="utf8") as f:
            f.write(json.dumps(record,ensure_ascii=False)+"\n")
        if rc:raise SystemExit(f"{step} failed ({rc}). See {log}. Resume this phase after correcting the cause.")

    def prompts(self):
        for key,m in [("libri32","libri32.jsonl"),("vctk12","vctk/test.jsonl")]:
            self.one("base","vmkit.evaluate","--manifest",CORE/"data"/m,"--assets",VM,"--out",self.root/key,
                     "--device","cpu","--threads",4,"--resume")
        self.one("base","sentence_case.py","--runs",self.root)

    def controls(self):
        def compare(inp,out,n,threads,*args):
            self.one("base","compare.py","--prompts",inp,"--out",out,"--count",n,"--threads",threads,
                     "--assets",VM,"--extra",EXTRA,*args)
        compare(self.base,self.edits,8,3)
        for name,n in [("libri32",32),("vctk12",12)]:
            compare(self.root/name,self.root/("quality_"+name),n,4,
                   "--methods","Original","AudioSeal","--conditions","identity","encodec")

    def f5(self):
        for sub in ["", "sentences"]:
            b=self.root/sub/"libri32"
            out=self.root/sub/"f5_8"
            self.one("f5","vmkit.clone","--embed-run",b,"--out",out,"--assets",WEIGHTS,"--device","cpu",
                     "--steps",32,"--count",8,"--resume")
            self.one("base","vmkit.decode_clones","--embed-run",b,"--clones",out,"--assets",VM,"--device","cpu")
        for stage in ["synthesize","decode"]:
            self.one("f5" if stage=="synthesize" else "base","clone_controls.py",stage,"--runs",self.root,
                     "--assets",WEIGHTS,"--extra",EXTRA,"--threads",4,"--device","cpu")

    def cosy(self):
        for tag in ["cosy8","sentences/cosy8","cosy_controls"]:
            b=self.root/Path(tag).parent/"libri32"
            extra=["--comparisons",self.edits,"--methods","AudioSeal","Timbre","WavMark"] if "controls" in tag else []
            for stage in ["synthesize","decode"]:
                self.one("cosy" if stage=="synthesize" else "base","other_models.py","cosy",stage,
                         "--repo",EXT/"src/cosy","--matcha",EXT/"src/matcha","--models",WEIGHTS/"cosy",
                         "--base",b,"--out",self.root/tag,"--threads",4,"--device","cpu","--assets",VM,
                         "--extra",EXTRA,*extra)

    def mask_main(self):
        self.mask((False,))

    def mask_controls(self):
        self.mask((True,))

    def mask(self, groups=(False,True)):
        for ctrl in groups:
            script="mask_controls.py" if ctrl else "mask_staged.py"
            tag="mask_controls" if ctrl else "mask8"
            extra=["--comparisons",self.edits,"--extra",EXTRA] if ctrl else ["--assets",VM]
            for phase in ["features","codes","semantic","first","full","wave","decode"]:
                self.one("mask" if phase!="decode" else "base",script,phase,"--repo",EXT/"src/amp",
                         "--base",self.base,"--out",self.root/tag,"--models",WEIGHTS/"mask",
                         "--w2v",WEIGHTS/"w2v","--device","cpu","--threads",4,*extra)

    def speech(self):
        for sub in ["","sentences"]:
            self.one("cosy","clone_audit.py","--runs",self.root/sub,"--camp",WEIGHTS/"cosy/campplus.onnx",
                     "--weights",EXT/"base.en.pt")

    def quality(self):
        self.one("base","lab.quality","--runs",self.root)

    def listen(self):
        self.one("base","listening.py","make","--runs",self.root,"--out",self.root/"listening")

PHASES=("prompts","controls","f5","cosy","mask","speech","quality","listen")
def main():
    if not __debug__:raise SystemExit("Use normal Python, without -O.")
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("phases",nargs="+",choices=("all","mask_main","mask_controls")+PHASES)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    series=Series(a.out)
    for phase in PHASES if a.phases==["all"] else a.phases:
        if phase=="all":p.error("Use 'all' by itself.")
        if phase not in ("prompts","listen") and not (EXT/"voice").exists():
            raise SystemExit("The full labpack folder is required for this stage.")
        getattr(series,phase)()
if __name__=="__main__":main()
