"""Measure AudioSeal candidate repetitions and paired CosyVoice sensitivity."""
from pathlib import Path
from types import SimpleNamespace
import sys,json,time,math,argparse,random,shutil
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"core")]
from lab.audioseal_run import JOBS
from lab.trial import sha,now,read,manifest
from lab.scale import prior
from lab.pipeline import EXT,EXTRA,WEIGHTS
from studio.environment import actual
from vmkit.common import dump,read_jsonl,stable_seed

DEMO=ROOT/"samples/audioseal-input"
STEPS={"write":730,"paired":1460,"s4":9,"s5":17,"replay":51}
ASSETS={
 "generator_base.pth":"7a845b5fbe9364a63a3909d8ab3fe064d13a76ae4c2e983573e08c69b7b51748",
 "detector_base.pth":"8a78e8a83584113523e161fc599fcab10fd0e94c04d2eb9d2fa1e9ec91ab69d9"}

def sources():
    return {s:sha(ROOT/s) for s in ("lab/audioseal_plan.json","lab/audioseal_work.py","lab/audioseal_run.py",
             "core/compare.py","core/other_models.py","core/vmkit/model.py","core/vmkit/common.py","lab/stage.py",
             "lab/pipeline.py","lab/scale.py","lab/trial.py","studio/environment.py","samples/audioseal-input/index.json",
             "labpack/site/audioseal/models.py","labpack/src/cosy/cosyvoice/cli/cosyvoice.py")}

def sealed(base,table,receipt):
    path=base/table
    mark=read(base/receipt)
    assert sha(path)==mark["sha256"]
    return read_jsonl(path)

def original(root):
    labels=iter(random.Random(2025).sample(range(65536),730))
    jobs=[]
    for name in ("dev-clean","dev-other"):
        folder=root/"trials"/name
        rows,_=prior(folder)
        ids=manifest(name)
        assert len(rows)==len(ids)
        for job,row in zip(ids,rows):
            assert job["id"]==row["id"] and job["speaker"]==row["speaker"]
            first=row["traces"][0]
            assert first["kind"]=="clean" and first["truth"] is None
            uid=job["id"]
            inp=(folder/first["file"]).relative_to(root).as_posix()
            jobs.append(dict(id=uid,key=uid,corpus=name,speaker=job["speaker"],truth=f"{next(labels):016b}",
                        prompt=first["file_sha256"],prompt_file=inp,file="audioseal/write/audio/"+uid+".wav"))
    assert len({j["id"] for j in jobs})==len({j["truth"] for j in jobs})==730
    return jobs

def utterances(root):
    folder=root/"suite"
    old=read(DEMO/"index.json")
    orig=sealed(folder/"cosy_controls","clones.jsonl","synthesize.json")
    ref={v["id"]:v for v in orig if v["method"]=="AudioSeal"}
    assert len(ref)==8 and old["found"]==["4507-16021-0051"]
    base=read(folder/"libri32/protocol.json")
    entries=base["manifest"][:8]
    assert set(ref)==set(old["sha256"])=={r["id"] for r in entries}
    variants={}
    for arm,run in (("w3","edits8"),("w4","quality_libri32")):
        loc=folder/run
        marked=sealed(loc,"measurements.jsonl","complete.json")
        lookup={m["id"]:m for m in marked if m["method"]=="AudioSeal" and m["condition"]=="identity"}
        for e in entries:
            uid=e["id"];v=lookup[uid]
            assert v["watermark"]==e["watermark"]
            variants[arm,uid]=((loc/v["file"]).relative_to(root).as_posix(),v["sha256"])
    for uid in old["found"]:
        variants["demo",uid]=("audioseal/input/"+uid+".wav",old["sha256"][uid])
    work={"s4":[],"s5":[],"main":[]}
    for e in entries:
        uid=e["id"];r=ref[uid]
        assert all(r[k]==e[k] for k in ("speaker","ref_text","target_text","id"))
        assert r["tts_seed"]==stable_seed(2025,uid+":tts") and r["prompt_sha256"]==variants["w3",uid][1]
        for arm in ("w3","w4","demo"):
            if (arm,uid) not in variants:continue
            inp,checksum=variants[arm,uid]
            for n in (4,5):
                stage="s"+str(n);key=arm+"_"+stage+"_"+uid
                filename=f"audioseal/{stage}/audio/{key}.wav"
                item=dict(id=uid,key=key,arm=arm,threads=n,truth=e["watermark"],speaker=r["speaker"],
                       ref_text=r["ref_text"],target=r["target_text"],seed=r["tts_seed"],
                       prompt=checksum,prompt_file=inp)
                if arm=="w3" and n==4:
                    work["main"].append(dict(**item,file="suite/cosy_controls/"+r["audio"],
                       sha256=r["audio_sha256"],sample_rate=r["sample_rate"],seconds=r["wall_seconds"]))
                else:work[stage].append(dict(**item,file=filename))
    return work

def input_job(uid,tag,filename,h,truth,**params):
    return dict(id=uid,key=tag+"_"+uid,file=filename,sha256=h,truth=truth,**params)

def jobs(root,step):
    if step=="write":return original(root)
    if step in ("s4","s5"):return utterances(root)[step]
    tasks=[]
    if step=="paired":
        pairs=prior(root/"audioseal/write")[0]
        for r in pairs:
            for role in ("clean","marked"):
                plain=role=="clean"
                tasks.append(input_job(r["id"],role,r["prompt_file" if plain else "file"],
                        r["prompt" if plain else "sha256"],None if plain else r["truth"],
                        corpus=r["corpus"],speaker=r["speaker"],role=role))
    elif step=="replay":
        groups=utterances(root)
        tracks=groups["main"]+prior(root/"audioseal/s4")[0]+prior(root/"audioseal/s5")[0]
        seen=set()
        for r in tracks:
            arm=r["arm"];uid=r["id"]
            if (arm,uid) not in seen:
                tasks.append(input_job(uid,arm+"_prompt",r["prompt_file"],r["prompt"],r["truth"],
                                       arm=arm,role="prompt",threads=None))
                seen.add((arm,uid))
            tasks.append(input_job(uid,arm+"_s"+str(r["threads"]),r["file"],r["sha256"],r["truth"],
                                   arm=arm,role="clone",threads=r["threads"]))
        assert len(seen)==17
    else:raise ValueError(step)
    return tasks

def file_check(root,f,h):
    p=root/f
    assert p.resolve().is_relative_to(root) and p.suffix==".wav" and sha(p)==h,f
    return p

def initialize(step):
    if step in ("s4","s5"):
        from other_models import build
        return build(SimpleNamespace(backend="cosy",repo=EXT/"src/cosy",models=WEIGHTS/"cosy",
                                     device="cpu",matcha=EXT/"src/matcha"))
    from compare import load_as
    for key,h in ASSETS.items():assert sha(EXTRA/key)==h
    return load_as(EXTRA)[0 if step=="write" else 1]

def measure(step,root,r,net):
    import torch,numpy as np,soundfile as sf
    from vmkit.model import load_audio
    from vmkit.common import seed_all
    new=step in ("s4","s5","write")
    wav=file_check(root,r["prompt_file"],r["prompt"]) if new else file_check(root,r["file"],r["sha256"])
    started=now()
    t=time.perf_counter()
    if new:
        if step=="write":
            x=load_audio(wav)
            with torch.inference_mode():y=net(x,r["truth"])
            sr=16000
            assert len(x)==len(y)
        else:
            seed_all(r["seed"])
            with torch.no_grad():y,sr=net(wav,dict(ref_text=r["ref_text"],target_text=r["target"]))
            assert sr==22050
        assert np.isfinite(y).all() and y.ndim==1 and np.mean(y*y)>1e-10 and sr*.5<len(y)<sr*60
        path=root/r["file"]
        assert path.resolve().is_relative_to(root/"audioseal"/step)
        path.parent.mkdir(exist_ok=True,parents=True)
        tmp=path.with_suffix(".part.wav")
        sf.write(tmp,y,sr,subtype="PCM_16")
        if path.exists():
            assert sha(tmp)==sha(path),"Orphan audio differs from resumed output"
            tmp.unlink()
        else:tmp.rename(path)
        data=dict(sha256=sha(path),samples=len(y),sample_rate=sr,fullscale=int((np.abs(y)>=1.).sum()))
    else:
        # No payload, prompt, or other metadata is sent to the AudioSeal reader.
        x=load_audio(wav,60)
        with torch.inference_mode():sc,pred=net(x)
        data=dict(samples=len(x),score=sc,pred=pred)
    return dict(**r,**data,started=started,ended=now(),seconds=time.perf_counter()-t)

def check_row(root,job,row,step,full):
    assert all(row[k]==v for k,v in job.items())
    assert math.isfinite(row["seconds"]) and row["seconds"]>0 and row["samples"]>0
    if full:
        file_check(root,row["file"],row["sha256"])
        if "prompt" in row:file_check(root,row["prompt_file"],row["prompt"])
    if step in ("paired","replay"):
        assert 0<=row["score"]<=1 and len(row["pred"])==16 and set(row["pred"])<={"1","0"}
    else:assert row["sample_rate"]==(16000 if step=="write" else 22050)

def run(home,step,n):
    import torch,importlib.metadata
    from fetch_other import lock
    torch.set_num_threads(n)
    assert n==JOBS[step][1] and torch.get_num_threads()==n and not torch.cuda.is_available()
    root=home.parent
    if home.name!="audioseal" or any((p/"FROZEN.json").exists() for p in (home,*home.parents)):
        raise ValueError("Use a new measurement tree")
    if step in ("s4","s5"):
        for uid in read(DEMO/"index.json")["found"]:
            current=home/"input"/(uid+".wav")
            src=DEMO/current.name
            current.parent.mkdir(parents=True,exist_ok=True)
            if not current.exists():shutil.copyfile(src,current)
            assert sha(current)==sha(src)==read(DEMO/"index.json")["sha256"][uid]
    parts=jobs(root,step)
    assert len(parts)==len({r["key"] for r in parts})==STEPS[step]
    base=home/step
    info=base/"protocol.json"
    params=dict(stage=step,threads=n,count=len(parts),environment=actual("cpu"),code=sources(),weights=ASSETS,
                audioseal=importlib.metadata.version("audioseal"),cosy=lock["cosy"])
    if info.exists():assert read(info)==params
    else:dump(info,params)
    net=initialize(step)
    start=now();begin=time.perf_counter();rows=[]
    for i,r in enumerate(parts,1):
        if (home/"PAUSE").is_file():raise SystemExit(75)
        f=base/"rows"/(r["key"]+".json")
        if not f.exists():dump(f,measure(step,root,r,net))
        row=read(f)
        check_row(root,r,row,step,True)
        rows.append(row)
        if i<4 or i%25==0 or len(parts)<60 or i==len(parts):print(now(),step,i,len(parts),round(time.perf_counter()-begin,2),flush=True)
    dest=base/"results.jsonl"
    tmp=dest.with_suffix(".part")
    with tmp.open("w",encoding="utf8",newline="\n") as f:
        for entry in rows:print(json.dumps(entry,separators=(",",":"),ensure_ascii=False,allow_nan=False),file=f)
    tmp.replace(dest)
    dump(base/"complete.json",dict(count=len(rows),table_sha256=sha(dest),protocol_sha256=sha(info),started=start,ended=now()))
    print("Complete",step,len(prior(base)[0]),sha(dest),flush=True)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage",choices=tuple(STEPS))
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--threads",type=int,required=True)
    args=p.parse_args()
    run(args.out.resolve(),args.stage,args.threads)
