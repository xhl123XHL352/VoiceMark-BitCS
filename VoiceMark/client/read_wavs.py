"""Blind reader process. Only numeric WAV filenames in the current directory, no catalog."""
from pathlib import Path
import argparse,datetime,hashlib,json,os,sys,time
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"core")]
from studio.environment import setup,ASSETS,actual

def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def utc():return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds")

def main():
    arg=argparse.ArgumentParser(description=__doc__)
    arg.add_argument("device",choices=("cpu","cuda","auto"))
    dev=arg.parse_args().device
    inputs=sorted(Path.cwd().iterdir())
    if not inputs or any(p.is_symlink() or not p.is_file() or p.name!=f"{i:03}.wav"
                         for i,p in enumerate(inputs,1)):
        raise SystemExit("只接收顺序编号的 WAV。")
    start=utc()
    device=setup(dev,2)
    from vmkit.model import VoiceMark
    from studio.replica import Replica
    import numpy as np,soundfile as sf,torch,torchaudio
    net=VoiceMark(ASSETS,device,2)
    reader=Replica(net)
    result=dict(pid=os.getpid(),started=start,environment=actual(device),revision=net.lock["revision"],
                weights={x["path"]:x["sha256"] for x in net.lock["files"] if x["path"].endswith((".pt",".pth"))},
                code={p.relative_to(ROOT).as_posix():digest(p) for p in
                      (Path(__file__).resolve(),ROOT/"studio/replica.py",ROOT/"core/vmkit/model.py")},
                readings=[])
    for i,p in enumerate(inputs,1):
        then=time.perf_counter()
        h=digest(p)
        x,sr=sf.read(p,dtype="float32",always_2d=True)
        if x.shape[1]!=1 or sr not in (16000,22050,24000) or not len(x) or not np.isfinite(x).all():
            raise ValueError("需要有效的 16、22.05 或 24 kHz 单声道录音")
        y=x[:,0]
        if sr!=16000:y=torchaudio.functional.resample(torch.from_numpy(y),sr,16000).numpy()
        score,pred,frames,logits=reader.decode(np.ascontiguousarray(y))
        if digest(p)!=h:raise ValueError("音频发生变化")
        result["readings"].append(dict(wav=p.name,sha256=h,rate=sr,samples=len(x),samples_16k=len(y),
            pred=pred,score=score,seconds=time.perf_counter()-then,frames=frames.tolist(),logits=logits.tolist()))
        print(f"  {i}/{len(inputs)}   {p.name}   {pred}   {score:.7f}",flush=True)
    result["finished"]=utc()
    with Path("blind.json").open("x",encoding="utf8",newline="\n") as f:
        json.dump(result,f,indent=2,ensure_ascii=False,allow_nan=False)
        f.write("\n")

if __name__=="__main__":main()
