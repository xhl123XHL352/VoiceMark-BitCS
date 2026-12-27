"""Read the same saved WAVs on CPU and CUDA, then cross the two feature tensors for one case."""
from pathlib import Path
import argparse
import hashlib
import json
import sys
import time
import wave

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"core")]
from studio.environment import ASSETS,actual,setup
from vmkit.common import dump,read_jsonl,digest
from lab.trial import read,now

PLAN=ROOT/"lab/readback_plan.json"
DESIGN=read(PLAN)
CONFIGS=tuple(b+str(t) for b in DESIGN["builds"] for t in DESIGN["threads"])
ENDS=tuple(DESIGN["endpoints"])
FOCUS=DESIGN["focus"]
ROLES=("clean","direct","suite")

def pin():
    return {p:digest(ROOT/p) for p in ("lab/readback.py","lab/readback_plan.json",
          "core/vmkit/model.py","studio/replica.py","studio/environment.py")}

def recordings(source):
    rows=[]
    for group,small in (("libri","libri32"),("vctk","vctk12")):
        large=source/"trials"/group
        suite=source/"suite"/small
        direct={r["id"]:r for r in read_jsonl(large/"results.jsonl")}
        listed={(r["id"],r["condition"]):r for r in read_jsonl(suite/"results.jsonl")}
        for uid in sorted(set(direct)&{k[0] for k in listed}):
            off,on=direct[uid]["traces"]
            raw=listed[uid,"original"]
            wm=listed[uid,"wm_identity"]
            assert off["kind"]=="clean" and on["kind"]=="marked"
            assert off["file_sha256"]==raw["audio_sha256"]==digest(suite/raw["audio"])
            assert wm["watermark"]==on["truth"]
            for role,path,h in (("clean",large/off["file"],off["file_sha256"]),
                                ("direct",large/on["file"],on["file_sha256"]),
                                ("suite",suite/wm["audio"],wm["audio_sha256"])):
                assert path.resolve().is_relative_to(source.resolve())
                assert digest(path)==h
                with wave.open(str(path)) as wav:
                    assert (wav.getnchannels(),wav.getsampwidth(),wav.getframerate())==(1,2,16000)
                    frames=wav.getnframes()
                rows.append(dict(id=uid,corpus=group,role=role,file=path.relative_to(source).as_posix(),
                                 samples=frames,sha256=h))
    assert len(rows)==99 and len({v["id"] for v in rows})==33
    return rows

def setup_run(name):
    stack=name[:-1]
    threads=int(name[-1])
    if stack=="compat":
        if not (ROOT/"accelerator/torch").is_dir():raise RuntimeError("Pack 12 is required")
        sys.path.insert(0,str(ROOT/"accelerator"))
    device=setup("cuda" if stack=="cuda" else "cpu",threads)
    import torch
    from studio.replica import Replica
    from vmkit.model import VoiceMark
    lib=Path(torch.__file__).resolve()
    if (ROOT/"runtime").resolve() in Path(sys.executable).resolve().parents:
        assert lib.is_relative_to((ROOT/("runtime" if stack=="cpu" else "accelerator")).resolve())
    if stack=="compat":assert torch.version.cuda is not None and not torch.cuda.is_available()
    model=VoiceMark(ASSETS,device,threads)
    engine=Replica(model)
    meta=dict(configuration=name,environment=actual(device),revision=model.lock["revision"],
              weights={r["path"]:r["sha256"] for r in model.lock["files"] if r["path"].endswith((".pt",".pth"))},
              code=pin(),started=now())
    return engine,meta

def fp(x):
    return x.detach().cpu().contiguous().numpy().astype("<f4",copy=False).tobytes()

def extract(net,z,s):
    import torch
    a=z-s
    frames,decoded,values=net.read(a)
    pred="".join(str(int(b)) for b in decoded[0].cpu().tolist())
    score=frames[0].mean().item()
    heads=values[0].cpu().tolist()
    scores=frames[0].cpu().tolist()
    assert len(heads)==4 and all(len(h)==16 for h in heads)
    assert all(torch.isfinite(x).all() for x in (z,s,values,frames))
    return dict(pred=pred,score=score,frame_scores=scores,logits=heads,
                residual_hash=hashlib.sha256(fp(a)).hexdigest())

def write_one(net,job,source,folder,name):
    import torch
    from vmkit.model import load_audio
    t=time.perf_counter()
    started=now()
    wav=source/job["file"]
    assert digest(wav)==job["sha256"]
    x=load_audio(wav)
    assert len(x)==job["samples"]
    with torch.inference_mode():
        z=net.codec.encoder(net.tensor(x))
        s,ids,_,_=net.codec.quantizer(z,n_q=1,st=0)
        assert z.shape==s.shape and z.shape[:2]==(1,1024)
        semantic=ids.reshape(-1).cpu().tolist()
        assert len(semantic)==z.shape[-1]
        output=extract(net,z,s)
        keep=(name in ENDS and job["id"]==FOCUS and job["role"]=="clean")
        hashes={}
        for label,tensor in (("encoder",z),("semantic",s)):
            raw=fp(tensor)
            hashes[label]=hashlib.sha256(raw).hexdigest()
            if keep:
                p=folder/(label+".f32")
                if p.exists():assert digest(p)==hashes[label]
                else:
                    with p.open("xb") as f:f.write(raw)
        if job["id"]==FOCUS and job["role"]=="clean":
            score,pred,frames,logits=net.decode(x)
            assert score==output["score"] and pred==output["pred"]
            assert frames.tolist()==output["frame_scores"] and logits.tolist()==output["logits"]
    return dict(job,**output,features=hashes,indices=semantic,started=started,seconds=time.perf_counter()-t)

def crossed(net,home,source):
    import torch,numpy as np
    features={}
    for name in ENDS:
        rows=read_jsonl(home/name/"results.jsonl")
        [ref]=[r for r in rows if r["id"]==FOCUS and r["role"]=="clean"]
        assert digest(source/ref["file"])==ref["sha256"]
        for field,h in ref["features"].items():
            file=home/name/(field+".f32")
            assert digest(file)==h
            a=np.fromfile(file,dtype="<f4").reshape(1,1024,len(ref["indices"]))
            features[name,field]=torch.from_numpy(a).to(net.device)
    result=[]
    with torch.inference_mode():
        for z in ENDS:
            for s in ENDS:
                start=now()
                tick=time.perf_counter()
                out=extract(net,features[z,"encoder"],features[s,"semantic"])
                result.append(dict(encoder=z,semantic=s,started=start,seconds=time.perf_counter()-tick,**out))
    return result

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name",choices=CONFIGS)
    parser.add_argument("--cross",action="store_true")
    parser.add_argument("--records",type=Path,default=ROOT/"records")
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--resume",action="store_true")
    a=parser.parse_args()
    if not __debug__:raise SystemExit("Please run without -O")
    if a.cross and a.name not in ENDS:parser.error("Only the two endpoint readers are used for crossing")
    home=a.out.resolve()
    if any((x/"FROZEN.json").exists() for x in [home,*home.parents]):parser.error("Use a fresh output path")
    group=("cross-" if a.cross else "")+a.name
    folder=home/group
    source=a.records.resolve()
    jobs=recordings(source)
    plan=folder/"protocol.json"
    if (folder/"complete.json").exists():raise SystemExit("Already completed: "+group)
    if (home/"PAUSE").is_file():raise SystemExit(75)
    net,meta=setup_run(a.name)
    meta.update(cross=a.cross,inputs=jobs)
    if plan.exists():
        previous=read(plan)
        if not a.resume or dict(meta,started=previous["started"])!=previous:
            raise ValueError("Incompatible settings or missing --resume")
    else:dump(plan,meta)
    dest=folder/"results.jsonl"
    print(now(),group,meta["environment"]["torch"],meta["environment"]["device"],flush=True)
    if a.cross:
        products=crossed(net,home,source)
        with dest.open("x",encoding="utf8",newline="\n") as f:
            for r in products:print(json.dumps(r,separators=(",",":"),allow_nan=False),file=f)
    else:
        prior=read_jsonl(dest) if dest.exists() else []
        with dest.open("a",encoding="utf8",newline="\n") as f:
            for k,job in enumerate(jobs):
                if (home/"PAUSE").is_file():raise SystemExit(75)
                if k<len(prior):
                    assert all(prior[k][z]==v for z,v in job.items())
                    continue
                result=write_one(net,job,source,folder,a.name)
                print(json.dumps(result,separators=(",",":"),allow_nan=False),file=f,flush=True)
                if (k+1)%15==0:print(now(),group,k+1,flush=True)
    rows=read_jsonl(dest)
    assert len(rows)==(4 if a.cross else len(jobs))
    dump(folder/"complete.json",dict(items=len(rows),protocol=digest(plan),table=digest(dest),ended=now()))
    print(now(),"Complete",group,len(rows),digest(dest),flush=True)
if __name__=="__main__":main()
