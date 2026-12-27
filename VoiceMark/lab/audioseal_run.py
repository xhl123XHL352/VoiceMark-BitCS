"""Supplementary AudioSeal and CosyVoice runs. Never change the primary suite."""
from pathlib import Path
import sys,argparse,json
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"core")]
from lab.pipeline import Series,digest
from lab.trial import read
from vmkit.common import read_jsonl

JOBS={"write":("base",4),"paired":("base",4),"s4":("cosy",4),"s5":("cosy",5),"replay":("base",4)}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("steps",nargs="+",choices=tuple(JOBS))
    p.add_argument("--records",type=Path,required=True,help="Root of the new measurement tree")
    p.add_argument("--resume",action="store_true")
    a=p.parse_args()
    root=a.records.resolve()
    if not __debug__ or any((q/"FROZEN.json").exists() for q in (root,*root.parents)):
        p.error("Use a fresh run with assertions enabled.")
    if len(set(a.steps))!=len(a.steps):p.error("Repeated stage")
    home=root/"audioseal"
    runner=Series(home)
    for step in a.steps:
        group,n=JOBS[step]
        out=home/step
        if (out/"complete.json").exists():
            if not a.resume:p.error("Refusing to overwrite a finished stage")
            from lab.scale import prior
            prior(out)
            print("Already complete",step,flush=True)
            continue
        if out.exists() and not a.resume:p.error("Review existing work before passing --resume")
        runner.one(group,"lab.audioseal_work",step,"--out",home,"--threads",n)

if __name__=="__main__":main()
