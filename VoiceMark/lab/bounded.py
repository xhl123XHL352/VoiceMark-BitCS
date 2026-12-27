"""Run a long CPU trial in small processes without changing or truncating the manifest."""
from pathlib import Path
import sys,os,time,json,argparse,subprocess,uuid,ctypes
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"core")]
from lab.trial import manifest,SETS,sha,now,read

def available():
    if os.name!="nt":return None
    class Memory(ctypes.Structure):
        _fields_=[("length",ctypes.c_ulong),("load",ctypes.c_ulong)]+[
            (k,ctypes.c_ulonglong) for k in ("ram","free","commit","room","vm","unused","ext")]
    m=Memory();m.length=ctypes.sizeof(m)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):return None
    return min(m.free,m.room)//(2**20)

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("group",choices=SETS)
    ap.add_argument("--out",type=Path,required=True)
    ap.add_argument("--rows",type=int,default=24,help="Target rows per subprocess")
    ap.add_argument("--reserve",type=int,default=2600,help="Restart after this row if free Windows memory falls below MiB")
    a=ap.parse_args()
    if not __debug__ or a.rows<2 or a.reserve<0:ap.error("Use normal Python and a positive block size")
    out=a.out.resolve()
    if any((q/"FROZEN.json").is_file() for q in (out,out.parent)):ap.error("Please choose a new folder")
    folder=out/a.group
    stop=out/"PAUSE";logs=out/"segments"
    logs.mkdir(parents=True,exist_ok=True)
    src=manifest(a.group)
    total=len(src)
    count=lambda:len(list((folder/"rows").glob("*.json")))
    if stop.exists():ap.error("PAUSE marker present. Do not start two trials in the same directory.")
    while True:
        start=now();base=count();own=None
        tag=uuid.uuid4().hex[:12]
        log=logs/(a.group+"-"+tag+".txt")
        print(start,"resume",base,"of",total,flush=True)
        args=["-B","-X","utf8","-u",str(ROOT/"lab/trial.py"),a.group,"--out",str(out),"--device","cpu","--resume"]
        reason="end"
        with log.open("x",encoding="utf8") as fp:
            p=subprocess.Popen([sys.executable,*args],cwd=ROOT,stdout=fp,stderr=subprocess.STDOUT,
                   env=dict(os.environ,PYTHONUTF8="1"))
            try:
                while p.poll() is None:
                    n=count()
                    # Place the stop marker before the final utterance of this segment.
                    # trial.py checks it only after writing the complete row atomically.
                    if own is None and n<total-1:
                        free=available()
                        due=(n-base>=a.rows-1)
                        if due or free is not None and free<a.reserve and n>base:
                            reason="rows" if due else "memory"
                            try:
                                with stop.open("x",encoding="ascii") as f:f.write(tag)
                                own=tag
                            except FileExistsError:pass
                    time.sleep(1)
            except BaseException:
                if p.poll() is None:p.terminate();p.wait(timeout=20)
                raise
            finally:
                if own is not None and stop.exists() and stop.read_text(encoding="ascii")==own:stop.unlink()
        rc=p.returncode
        n=count()
        stats=dict(start=start,ended=now(),group=a.group,device="cpu",begin=base,completed=n,reason=reason,exit=rc,
                   logfile=log.name,log_sha256=sha(log),source=sha(ROOT/"lab/trial.py"),runner=sha(Path(__file__)))
        with (logs/"history.jsonl").open("a",encoding="utf8") as h:print(json.dumps(stats),file=h)
        print(stats["ended"],n,total,rc,reason,flush=True)
        if rc==0:break
        if rc!=75 or own is None or n<=base or stop.exists():
            print(log.read_text(encoding="utf8")[-1200:])
            raise SystemExit(rc or 1)
    done=read(folder/"complete.json")
    assert done["count"]==total==count() and done["table_sha256"]==sha(folder/"results.jsonl")
    print("All inputs verified",total,flush=True)

if __name__=="__main__":main()
