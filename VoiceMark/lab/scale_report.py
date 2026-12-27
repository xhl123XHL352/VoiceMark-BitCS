"""Construct separate paired F5 statistics. Transfer inputs are reused, never new speakers."""
from pathlib import Path
from collections import Counter,defaultdict
import sys,statistics,math,random
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"core")]
from lab.scale_v2 import ALL,plans,prior,track,verify_wave,verify_read,CHANGED,PROTOCOL
from lab.trial import read,sha,DIRECT,NEW
from lab.statistics_vm import summary,match_row
from vmkit.common import read_jsonl,stable_seed,code_fingerprint

def score_bank(uid,word,pred):
    # Reuse the prompt's 100-candidate bank, including its true code.
    index=int(word,2)
    pool=random.Random(stable_seed(2025,uid+":bank")).sample(range(65535),99)
    bank=[index]+[k+(k>=index) for k in pool]
    num=int(pred,2)
    ds=[(num^v).bit_count() for v in bank]
    shortest=min(ds)
    return 1-(1/ds.count(shortest) if ds[0]==shortest else 0)

def comparison(traces):
    pos=[v for v in traces if v["kind"]=="marked"]
    clean=[v for v in traces if v["kind"]=="clean"]
    assert len(clean)==len(pos)>0 and {x["id"] for x in pos}=={x["id"] for x in clean}
    groups=defaultdict(list)
    for row in pos:groups[row["speaker"]].append(row)
    first=sum(x["prompt_pred"]==x["truth"] for x in pos)
    both=sum(x["prompt_pred"]==x["truth"]==x["pred"] for x in pos)
    same=sum(x["prompt_pred"]==x["pred"] for x in pos)
    stats=summary(pos)
    # Paired change in exact message success. Resample whole speakers, weighting by number of recordings.
    effect=[(sum(int(v["errors"]==0)-int(v["prompt_pred"]==v["truth"]) for v in rows),len(rows))
            for _,rows in sorted(groups.items())]
    rng=random.Random(2025)
    boot=[]
    for _ in range(5000):
        pool=rng.choices(effect,k=len(effect))
        boot.append(sum(x for x,n in pool)/sum(n for x,n in pool))
    boot.sort()
    stats.update(speakers=len(groups),clean_over=sum(v["score"]>=.01 for v in clean),prompt_exact=first,
                 exact_both=both,changed=len(pos)-same,lost=first-both,gained=stats["exact"]-both,
                 exact_and_gate=sum(v["errors"]==0 and v["score"]>=.01 for v in pos),
                 trimmed=sum(v["clipped_prompt"] for v in pos),multi=sum(v["batches"]>1 for v in pos),
                 delta=(stats["exact"]-first)/len(pos),delta_low=boot[124],delta_high=boot[4874],replicates=5000)
    return stats

def validate_proof(loc,source_hash,n,version=2):
    synth=read(loc/"synth/protocol.json");det=read(loc/"read/protocol.json")
    for stage,x in (("synth",synth),("read",det)):
        assert x["direct_reference"]==source_hash and x["stage"]==stage and x["count"]==n
        assert x["name"]==loc.name and x["version"]==version
        if version==2:
            assert x["sentence_case"]==(loc.name in CHANGED) and all(p in x["files"] for p in PROTOCOL)
        else:assert "lab/scale.py" in x["files"] and version==1
        for name,h in x["files"].items():assert sha(ROOT/name)==h,name
    assert det["source_table"]==sha(loc/"synth/results.jsonl")
    s=synth["settings"];r=det["settings"]
    assert s["model"]=="F5TTS_Base" and s["nfe_step"]==32 and s["package"]=="1.1.4"
    for name,h in s["inference"].items():assert sha(ROOT/name)==h
    assert r["components"]==code_fingerprint() and r["reader"]==sha(ROOT/"studio/replica.py")
    assert r["matcher"]==sha(ROOT/"studio/decision.py")
    return dict(version=version,sentence_case=synth.get("sentence_case",False),synth=synth["environment"],read=det["environment"],model=s["model"],
                precision=s["precision"],steps=s["nfe_step"],files=n)

def load_group(build,src,name):
    home=build.root/"scale"/name
    jobs,t=plans(name,build.root/"trials",None)
    audios,_=prior(home/"synth")
    decoded,_=prior(home/"read")
    assert len(jobs)==len(audios)==len(decoded)
    info=validate_proof(home,t,len(jobs))
    produced=[]
    for job,clip,row in zip(jobs,audios,decoded):
        assert all(clip[k]==v for k,v in job.items())
        assert clip["file"]=="audio/"+track(job)+".wav"
        verify_read(job,clip,row)
        if build.full:
            assert read(home/"synth/rows"/(track(job)+".json"))==clip
            assert read(home/"read/rows"/(track(job)+".json"))==row
            verify_wave(home/"synth",job,clip)
        origin=src[job["id"],job["kind"]]
        assert job["prompt_sha256"]==origin["sha256"] and job["speaker"]==origin["speaker"]
        assert job["corpus"]==origin["corpus"]
        truth=origin["truth"]
        loss=score_bank(job["id"],truth,row["pred"]) if truth and name in DIRECT else None
        v=build.add("expanded","scale/"+name,Path("scale")/name/"synth"/clip["file"],row,
             group=name,kind=job["kind"],chain="f5",engine="F5-TTS",family="f5pair" if name in DIRECT else "f5trio",
             truth=truth,pred=row["pred"],score=row["score"],far=loss,src=row["sha256"],
             source_sha256=origin["source_sha256"],prompt=origin["sha256"],prompt_row=origin["row"],
             prompt_score=origin["score"],prompt_pred=origin["pred"],duration=clip["duration"],time=clip["started"],
             item_seconds=clip["seconds"],read_seconds=row["seconds"],ref_text=job["ref_text"],seed=job["seed"],
             target=job["target_text"],target_id=job["target_id"],clipped_prompt=clip["clipped_prompt"],
             used_seconds=clip["preprocessed_seconds"],batches=clip["generation_batches"],flags=",".join(row["flags"]),
             float_peak=clip["peak"],fullscale_samples=clip["clipped"],generated_samples=clip["frames"])
        if name in NEW:match_row(v)
        produced.append(v)
    info.update(short_or_silent=sum(bool(r["flags"]) for r in produced),hours=sum(v["duration"] for v in produced)/3600,
                clipped_prompts=sum(v["clipped_prompt"] for v in produced),batches_gt_one=sum(v["batches"]>1 for v in produced))
    return produced,info

def compile_scale(build):
    from lab.summarize import to_csv
    src={(v["id"],v["kind"]):v for v in build.rows if v["bucket"] in ("direct","open") and v["chain"]=="raw"}
    data=[];direct={};trios={};sets={};paths=[]
    for name in ALL:
        loc=build.root/"scale"/name
        if not build.need(loc/"read/complete.json"):continue
        rows,sets[name]=load_group(build,src,name)
        data.extend(rows)
        if name in DIRECT:direct[name]=comparison(rows)
        else:
            trios[name]={kind:summary([v for v in rows if v["kind"]==kind]) for kind in ("clean","unknown","registered")}
    if not data:return
    if set(direct)==set(DIRECT):
        direct={"all":comparison([v for v in data if v["family"]=="f5pair"]),**direct}
    if "dev-clean" in trios and "dev-other" in trios:
        trios["dev"]={kind:summary([r for r in data if r["corpus"].startswith("dev-") and r["kind"]==kind])
                      for kind in ("clean","unknown","registered")}
    for row in data:
        paths.append({k:row.get(k) for k in ("row","corpus","id","speaker","kind","seed","truth","prompt_row","prompt_pred",
           "prompt_score","pred","score","errors","far","previous","result","old","new","prompt","sha256","duration",
           "batches","clipped_prompt","used_seconds","flags","float_peak","fullscale_samples","generated_samples","time","item_seconds","read_seconds","file","target_id","ref_text","target")})
    to_csv(build.out/"f5-observations.csv",paths)
    if direct:to_csv(build.out/"f5-pairs.csv",[dict(corpus=key,**value) for key,value in direct.items()])
    build.meta["scale"]=dict(direct=direct,transfer=trios,groups=sets,count=len(data),
              pairs=sum(x["family"]=="f5pair" for x in data),triples=sum(x["family"]=="f5trio" for x in data))
    from lab.scale_quality import fullscale
    fullscale(build,data)
    if not build.partial:
        assert len(data)==11990 and direct["all"]["n"]==4600 and direct["all"]["speakers"]==150
        assert trios["dev"]["registered"]["n"]==730 and trios["mandarin"]["registered"]["n"]==200
