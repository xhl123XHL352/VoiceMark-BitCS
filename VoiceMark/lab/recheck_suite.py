"""Decode the suite's 692 saved files a second time from WAV, including missing WavMark payloads.

An input job contains only a path, digest and detector name. References and previous
predictions are rejoined after inference. The 52 EnCodec-only outputs have no reader.
"""
from pathlib import Path
from collections import Counter,defaultdict
import sys,time,math,gc,json,argparse
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"core")]
from lab.stage import configure,EXT
from lab.trial import read,sha,now
from studio.environment import actual,ASSETS
from vmkit.common import dump,read_jsonl,code_fingerprint
EXTRA=EXT/"extra"
GROUPS=("VoiceMark","AudioSeal","Timbre","WavMark")
TAGS=("libri32","vctk12","edits8","quality_libri32","quality_vctk12","f5_8","cosy8","mask8",
      "f5_controls","cosy_controls","mask_controls","sentences/f5_8","sentences/cosy8")

def jobs(suite):
    checks={};inputs=defaultdict(list);seen=set();skip=0
    for tag in TAGS:
        folder=suite/tag
        source=tag in TAGS[:2]
        comparison=tag in TAGS[2:5]
        f5=tag.endswith("f5_8")
        table=folder/("measurements.jsonl" if comparison else "results.jsonl")
        final="completion.json" if source else "complete.json" if comparison else "decode_completion.json" if f5 else "decode.json"
        lock=read(folder/final)
        h=sha(table)
        assert h==lock["results_sha256" if source or f5 else "sha256"]
        checks[table.relative_to(suite).as_posix()]=h
        for r in read_jsonl(table):
            if comparison and r["method"]=="Original":
                assert r["condition"]=="encodec" and "prediction" not in r
                skip+=1;continue
            detector=r.get("method","VoiceMark")
            if detector=="Original":detector="VoiceMark"
            assert detector in GROUPS
            f=folder/r["file" if comparison else "audio"]
            assert f.resolve().is_relative_to(folder) and f.suffix.lower()==".wav"
            key=f.relative_to(suite).as_posix()
            assert key not in seen
            seen.add(key)
            inputs[detector].append(dict(file=key,sha256=r["sha256" if comparison else "audio_sha256"],detector=detector))
    assert len(seen)==692 and skip==52
    assert {k:len(v) for k,v in inputs.items()}==dict(VoiceMark=292,AudioSeal=192,Timbre=104,WavMark=104)
    return inputs,checks

def environment(threads):
    import compare
    dependencies={"core/compare.py","studio/replica.py","lab/recheck_suite.py","lab/stage.py","studio/environment.py"}
    hashes={name:sha(ROOT/name) for name in sorted(dependencies)}
    for path,(_,h) in compare.FILES.items():
        assert sha(EXTRA/path)==h
        hashes["labpack/extra/"+path]=h
    return dict(components=code_fingerprint(),code=hashes,environment=actual("cpu"),
              source="PCM WAV, first channel, torchaudio resample to 16000 Hz",threads=threads)

def reader(detector,threads):
    if detector=="VoiceMark":
        from studio.replica import Replica
        from vmkit.model import VoiceMark
        r=Replica(VoiceMark(ASSETS,"cpu",threads))
        def extract(signal):return r.decode(signal)[:2]
        return extract
    import compare
    return {"AudioSeal":compare.load_as,"WavMark":compare.load_wav,"Timbre":compare.load_tm}[detector](EXTRA)[1]

def record(base,v):
    return base/"rows"/v["detector"]/(v["file"].replace("/","_")+".json")

def execute(a):
    configure("base",a.threads)
    import torch
    from vmkit.model import load_audio
    data,locks=jobs(a.suite)
    meta=dict(**environment(a.threads),tables=locks)
    assert torch.get_num_threads()==a.threads
    p=a.out/"protocol.json"
    if p.exists():
        if not a.resume:raise ValueError("Use --resume with the same configuration")
        assert read(p)==meta
    else:dump(p,meta)
    out=[]
    t=time.perf_counter()
    for key in GROUPS:
        print(now(),key,len(data[key]),flush=True)
        detect=reader(key,a.threads)
        for job in data[key]:
            if (a.out/"PAUSE").exists():raise SystemExit(75)
            path=a.suite/job["file"]
            assert sha(path)==job["sha256"]
            f=record(a.out,job)
            if not f.exists():
                start=now();tic=time.perf_counter()
                with torch.inference_mode():score,pred=detect(load_audio(path,60))
                dump(f,dict(**job,started=start,seconds=time.perf_counter()-tic,pred=pred,score=score))
            r=read(f)
            assert all(r[k]==v for k,v in job.items())
            out.append(r)
            if len(out)%10==0 or len(out)==1:print(now(),key,len(out),round(time.perf_counter()-t,2),flush=True)
        del detect
        gc.collect()
    q=a.out/"results.jsonl"
    if q.exists():assert read_jsonl(q)==out
    else:
        tmp=q.with_suffix(".part")
        with tmp.open("w",encoding="utf8",newline="\n") as f:
            for v in out:print(json.dumps(v,ensure_ascii=False,separators=(",",":"),allow_nan=False),file=f)
        tmp.replace(q)
    if not (a.out/"complete.json").is_file():
        dump(a.out/"complete.json",dict(count=len(out),table_sha256=sha(q),protocol_sha256=sha(p),ended=now()))
    print(now(),"Fresh blind reads",len(out),sha(q),flush=True)

def compile_recheck(build):
    from lab.summarize import to_csv
    from lab.scale import prior
    path=build.root/"suite_read"
    if not build.need(path/"complete.json"):return
    original={v["file"].removeprefix("suite/"):v for v in build.rows if v["bucket"]=="suite" and v["status"]!="signal_only"}
    tasks,locks=jobs(build.root/"suite")
    data,_=prior(path)
    meta=read(path/"protocol.json")
    assert meta["tables"]==locks and meta["components"]==code_fingerprint()
    assert meta["environment"]["threads"]==meta["threads"] and meta["environment"]["device"]=="cpu"
    for file,h in meta["code"].items():assert sha(ROOT/file)==h
    assert len(original)==len(data)==692
    notes=[];stats=[]
    for job,v in zip([w for name in GROUPS for w in tasks[name]],data):
        assert all(v[k]==x for k,x in job.items())
        if build.full:assert read(record(path,v))==v
        first=original.pop(v["file"])
        assert first["sha256"]==v["sha256"]
        key=v["detector"];pred=v["pred"]
        assert math.isfinite(v["seconds"]) and v["seconds"]>0
        if pred is None:assert key=="WavMark"
        else:assert len(pred)==(10 if key=="Timbre" else 16) and set(pred)<={"0","1"}
        scored=key in ("AudioSeal","VoiceMark")
        assert scored==(v["score"] is not None)==(first["score"] is not None)
        if scored:assert 0<=v["score"]<=1
        notes.append(dict(row=first["row"],id=first["id"],method=first["method"],run=first["run"],kind=first["kind"],
                   **v,initial_pred=first["pred"],initial_score=first["score"],same=pred==first["pred"],
                   score_delta=abs(v["score"]-first["score"]) if scored else None,
                   same_gate=(v["score"]>=.01)==(first["score"]>=.01) if key=="VoiceMark" else None))
    assert not original
    for name in GROUPS:
        sub=[v for v in notes if v["detector"]==name]
        stats.append(dict(detector=name,n=len(sub),same=sum(r["same"] for r in sub),
                  missing=sum(r["pred"] is None for r in sub),both_missing=sum(r["pred"] is None and r["same"] for r in sub),
                  same_gate=sum(r["same_gate"] for r in sub) if name=="VoiceMark" else None,
                  max_delta=max((r["score_delta"] for r in sub if r["score_delta"] is not None),default=None)))
    to_csv(build.out/"suite-blind-check.csv",notes)
    build.meta["suite_read"]=dict(threads=meta["threads"],rows=len(notes),same=sum(v["same"] for v in notes),
              groups=stats,changed=[v["row"] for v in notes if not v["same"]])

if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--suite",type=Path,default=ROOT/"records/suite")
    ap.add_argument("--out",type=Path,required=True)
    ap.add_argument("--threads",type=int,default=4)
    ap.add_argument("--resume",action="store_true")
    a=ap.parse_args()
    a.suite=a.suite.resolve();a.out=a.out.resolve()
    if not __debug__ or not 1<=a.threads<=16:ap.error("Invalid arguments")
    if any((p/"FROZEN.json").exists() for p in (a.out,*a.out.parents)):ap.error("Choose an unsealed location")
    execute(a)
