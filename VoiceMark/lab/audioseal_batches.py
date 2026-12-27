"""Keep CPU AudioSeal inference bounded by restarting only between completed utterances."""
import argparse,json,sys,threading,uuid
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"core")]
from lab.audioseal_run import JOBS
from lab.audioseal_work import STEPS
from lab.bounded import available
from lab.pipeline import Series
from lab.trial import read,sha,now
from lab.scale import prior
from vmkit.common import read_jsonl

def process(root,steps,write,paired,reserve):
    home=root/"audioseal"
    if not __debug__ or any((p/"FROZEN.json").exists() for p in (home,*home.parents)):
        raise ValueError("Please use a new directory with normal Python.")
    pause=home/"PAUSE"
    output=home/"batches.jsonl"
    series=Series(home)
    for step in steps:
        total=STEPS[step]
        limit=write if step=="write" else paired
        folder=home/step
        def count():return len(list((folder/"rows").glob("*.json")))
        while not (folder/"complete.json").is_file():
            if pause.exists():raise SystemExit("A PAUSE marker is present. Check for an active run.")
            before=count()
            print(now(),step,before,total,"before segment",flush=True)
            tag=uuid.uuid4().hex
            finish=threading.Event()
            state=dict(started=now(),stage=step,begin=before,block=limit,reserve=reserve,reason="end")
            def monitor():
                while not finish.wait(.5):
                    n=count()
                    if n<=before or n>=total-1:continue
                    room=available()
                    if n-before<limit-1 and (room is None or room>=reserve):continue
                    try:
                        with pause.open("x",encoding="ascii") as f:f.write(tag)
                        state.update(reason="block" if n-before>=limit-1 else "memory",available=room)
                    except FileExistsError:pass
                    return
            monitor_thread=threading.Thread(target=monitor,daemon=True)
            monitor_thread.start()
            failed=None
            try:
                group,n=JOBS[step]
                series.one(group,"lab.audioseal_work",step,"--out",home,"--threads",n)
            except SystemExit as e:failed=e
            finally:
                finish.set()
                monitor_thread.join()
                owned=pause.is_file() and pause.read_text(encoding="ascii")==tag
                if owned:pause.unlink()
            last=read_jsonl(home/"logs/runs.jsonl")[-1]
            assert last["command"][7]==step and last["start"]>=state["started"]
            state.update(completed=count(),ended=now(),log=last["log"],status=last["exit"],
                         source=sha(Path(__file__)),worker=last["script_sha256"])
            with output.open("a",encoding="utf8",newline="\n") as f:
                print(json.dumps(state,ensure_ascii=False),file=f)
            print(now(),step,state["completed"],total,state["reason"],last["exit"],flush=True)
            if failed and not (owned and last["exit"]==75 and state["completed"]>before):
                raise failed
            if pause.exists():raise SystemExit(75)
            if not failed:break
        assert len(prior(folder)[0])==total==count()
        print(step,"verified",total,flush=True)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("steps",nargs="+",choices=["write","paired"])
    parser.add_argument("--records",type=Path,required=True)
    parser.add_argument("--write",type=int,default=20)
    parser.add_argument("--paired",type=int,default=120)
    parser.add_argument("--reserve",type=int,default=3500)
    args=parser.parse_args()
    if len(set(args.steps))!=len(args.steps) or min(args.write,args.paired)<2 or args.reserve<0:
        parser.error("Check the requested stages, block sizes and memory reserve.")
    process(args.records.resolve(),args.steps,args.write,args.paired,args.reserve)

if __name__=="__main__":main()
