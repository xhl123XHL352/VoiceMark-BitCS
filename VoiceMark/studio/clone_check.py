"""One isolated ASR + CAMPPlus pass. Accept audio and language only, never a text prompt."""
import argparse,json,math,os,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"core")]
from lab.content import Checker,WHISPER,EXT,setup,sha,actual

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("directory",type=Path)
    p.add_argument("language",choices=["en","zh"])
    p.add_argument("device",choices=["cpu","cuda"])
    a=p.parse_args()
    folder=a.directory.resolve()
    os.environ.update(HF_HUB_OFFLINE="1",TRANSFORMERS_OFFLINE="1",NUMBA_NUM_THREADS="1",
                      MPLCONFIGDIR=str(folder/"mpl"),TEMP=str(folder),TMP=str(folder),TMPDIR=str(folder))
    sys.path.extend(str(s) for s in (WHISPER,EXT/"site",EXT/"optional"))
    t0=time.perf_counter()
    dev=setup(a.device,2)
    net=Checker(dev,2)
    net.configure(a.language)
    rows=[]
    for key in ("source","clone"):
        f=folder/(key+".wav")
        r=net.process(f)
        rows.append((key,dict(sha256=sha(f),samples=r["samples"],transcript=r["transcript"]),r["vector"]))
    sim=math.fsum(x*y for x,y in zip(rows[0][2],rows[1][2]))
    assert -1.00001<=sim<=1.00001
    receipt=dict(environment=actual(dev),model=net.cfg,cosine=sim,elapsed=time.perf_counter()-t0,
                 code={v:sha(ROOT/v) for v in ("studio/clone_check.py","studio/live.py","lab/content.py")},
                 readings={k:v for k,v,_ in rows})
    with (folder/"response.json").open("x",encoding="utf8") as output:
        json.dump(receipt,output,ensure_ascii=False,allow_nan=False)

if __name__=="__main__":main()
