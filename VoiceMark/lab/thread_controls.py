"""Follow-up diagnostic. Cross 4/5 writer threads, 4/6 MaskGCT threads and 4/5 reader threads.

Never replace the primary 4/4/4 measurements. Stage logs capture the actual argument
vectors and file hashes. The original run.sh supplied 5/6/default-5 as command defaults.
"""
from pathlib import Path
import sys,argparse
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"core")]
from lab.pipeline import Series,CORE,VM,EXT,WEIGHTS
COMBOS=((4,4),(5,4),(5,6),(4,6),("demo",4))
STAGES=("write5","inputs","wdemo_s4","w5_s4","w5_s6","w4_s6","read5")
MASK=("features","codes","semantic","first","full","wave","decode")

class Replay(Series):
    def __init__(self,folder,suite):
        self.suite=Path(suite).resolve()
        if (Path(folder).resolve().parent/"FROZEN.json").is_file():raise ValueError("Use a new location")
        super().__init__(folder)
    def prompts_folder(self,n):
        if n=="demo":return self.root/"libri8_demo"
        return self.suite/"libri32" if n==4 else self.root/"libri32_t5"
    def generation(self,w,s):
        return self.suite/"mask8" if (w,s)==(4,4) else self.root/f"w{w}_s{s}"
    def apply(self,stage):
        if stage=="write5":
            self.one("base","vmkit.evaluate","--manifest",CORE/"data/libri32.jsonl","--assets",VM,
                    "--out",self.prompts_folder(5),"--device","cpu","--threads",5,"--resume")
        elif stage=="inputs":
            self.one("base","lab.prompt_input","--primary",self.prompts_folder(4),"--out",self.prompts_folder("demo"))
        elif stage=="read5":
            for w,s in COMBOS:
                self.one("base","lab.thread_read","--input",self.generation(w,s),
                           "--out",self.root/"read5"/f"w{w}_s{s}","--threads",5)
        else:
            w,s=("demo",4) if stage=="wdemo_s4" else (int(stage[1]),int(stage[4]))
            assert (w,s) in COMBOS[1:]
            for phase in MASK:
                self.one("mask" if phase!="decode" else "base","mask_staged.py",phase,"--repo",EXT/"src/amp",
                         "--base",self.prompts_folder(w),"--out",self.generation(w,s),"--models",WEIGHTS/"mask",
                         "--w2v",WEIGHTS/"w2v","--device","cpu","--threads",4 if phase=="decode" else s,"--assets",VM)

def main():
    if not __debug__:raise SystemExit("Use normal Python.")
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("stages",nargs="+",choices=("all",*STAGES))
    ap.add_argument("--suite",type=Path,default=ROOT/"records/suite")
    ap.add_argument("--out",type=Path,required=True)
    a=ap.parse_args()
    job=Replay(a.out,a.suite)
    for stage in STAGES if a.stages==["all"] else a.stages:
        if stage=="all":ap.error("Use all alone")
        job.apply(stage)
if __name__=="__main__":main()
