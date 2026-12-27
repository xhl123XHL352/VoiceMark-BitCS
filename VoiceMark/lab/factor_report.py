"""Join independent outputs for each item of the three-factor text intervention."""
from collections import defaultdict,Counter
from pathlib import Path
import math,random
from lab.factor import (ROOT,jobs,prior,sha,track,code,check,STAGES,CODES,TOTAL,read,CORPORA)
from vmkit.common import read_jsonl
from lab.content_report import Gallery

def generations():
    previous=ROOT/"lab/history/factor-before-speech.py.txt"
    previous_id="a77a4cb9720aa8afcf123bc0ba1f3cca7f29b2b315e77b1506ab432bbc195afa"
    assert sha(previous)==previous_id
    # The only difference is import precedence for the separate speech worker.
    insertion=('        # Prefer the same pinned ASR source used by both primary rounds.\n'
               '        if a.stage=="speech":\n'
               '            from lab.content import WHISPER\n'
               '            sys.path.insert(0,str(WHISPER))\n')
    current=ROOT/"lab/factor.py"
    assert current.read_text(encoding="utf8").replace(insertion,"")==previous.read_text(encoding="utf8")
    return previous_id,sha(current)

def history(home):
    previous,current=generations()
    logs=home/"logs"
    events=read_jsonl(logs/"history.jsonl")
    found=set();totals=Counter();complete=set();issues=[]
    for item in events:
        stage=item["stage"]
        assert stage in STAGES and stage not in complete and totals[stage]==item["before"]
        if stage!="synth":assert "synth" in complete
        assert item["before"]<=item["after"]<=TOTAL and item["started"]<=item["ended"] and item["seconds"]>0
        totals[stage]=item["after"]
        args=[v.replace("\\","/") for v in item["command"]]
        spec=read(home/stage/"protocol.json")["environment"]
        assert args[:9]==["-B","-X","utf8","-u","{PROJECT}/lab/factor.py",stage,"--records","{RECORDS}","--device"]
        assert args[9] in ("auto",spec["device"]) and args[10:12]==["--threads",str(spec["threads"])]
        assert args[12:] in ([],["--resume"])
        assert item["runner"]==sha(ROOT/"lab/factor_run.py")
        if item["worker"]==previous and stage=="speech":
            assert item["exit"]!=0 and item["before"]==item["after"]==0
        else:
            assert item["worker"]==read(home/stage/"protocol.json")["code"]["lab/factor.py"]
        assert item["worker"] in (previous,current)
        log=logs/item["log"]
        assert log.parent==logs and log not in found and sha(log)==item["sha256"]
        found.add(log)
        if item["exit"]==0:
            assert item["after"]==TOTAL
            end=f"Complete {stage} {TOTAL} {sha(home/stage/'results.jsonl')}"
            assert end in log.read_text(encoding="utf8")
            complete.add(stage)
        else:issues.append(dict(stage=stage,log=log.name,exit=item["exit"]))
    assert complete==set(STAGES) and set(logs.glob("*.txt"))==found
    return dict(invocations=len(events),restarts=issues,index=sha(logs/"history.jsonl"))

def collect(build):
    home=build.root/"factor"
    tasks,direct=jobs(build.root)
    origin=build.root/"uppercase"
    lamps=code()
    previous,latest=generations()
    stages={}
    for name in STAGES:
        base=home/name
        current=read(base/"protocol.json")
        records,h=prior(base)
        stages[name]=records
        assert current["count"]==len(records)==len(tasks)==TOTAL and current["stage"]==name and current["version"]==1
        assert current["upstream"]==(None if name=="synth" else sha(home/"synth/results.jsonl"))
        worker=current["code"]["lab/factor.py"]
        assert worker==latest or (name!="speech" and worker==previous)
        assert current["direct"]==direct and current["code"]=={**lamps,"lab/factor.py":worker}
        for corpus in CORPORA:
            control=origin/("content" if name=="speech" else "scale")/corpus/("generated" if name=="speech" else name)
            reference=read(control/"protocol.json")
            assert current["environment"]==reference["environment"] and current["settings"]==reference["settings"],name
        if build.full:assert len(list((base/"rows").glob("*.json")))==len(tasks)
        for task,clip,v in zip(tasks,stages["synth"],records):
            check(name,task,clip,v,home/"synth",build.full)
            if build.full:assert read(base/"rows"/(track(task)+".json"))==v
    return tasks,stages,history(home)

def get_rows(build,tasks,stages):
    gallery={k:Gallery(prior(build.root/"content"/k/"source")[0]) for k in CORPORA}
    raw={r["id"]:r for r in build.rows if r["bucket"]=="open" and r["chain"]=="raw" and r["kind"]=="registered"}
    newer={r["id"]:r for r in build.rows if "upper_wave" in r and r["kind"]=="registered"}
    result=[]
    for task,clip,v,w in zip(tasks,*[stages[s] for s in STAGES]):
        uid=task["id"];k=task["condition"]
        r=raw[uid];bench=newer.get(uid)
        assert r["sha256"]==task["prompt_sha256"] and r["speaker"]==task["speaker"]
        if bench:
            assert bench["prompt"]==r["sha256"] and bench["seed"]==task["seed"] and bench["target_id"]==task["target_id"]
        else:assert build.partial
        match=gallery[task["corpus"]].match(w)
        errors=(int(v["pred"],2)^int(r["truth"],2)).bit_count()
        exact=not errors and v["score"]>=.01
        aligned=w["edits"]==0 and match["camp_hit"]
        counterpart=None
        if k in ("000","111") and bench:counterpart=bench["upper_wave" if k=="000" else "sha256"]
        assert w["samples"]==v["samples_16k"]
        result.append(dict(id=uid,condition=k,corpus=task["corpus"],speaker=task["speaker"],source_row=r["row"],
            target_id=task["target_id"],seed=task["seed"],ref_text=task["ref_text"],target=task["target_text"],
            prompt=r["sha256"],processed=clip["preprocessed_sha256"],file="factor/synth/"+clip["file"],
            sha256=w["sha256"],duration=clip["duration"],batches=clip["generation_batches"],flags=",".join(v["flags"]),
            truth=r["truth"],pred=v["pred"],errors=errors,score=v["score"],recovered=exact,asr=w["transcript"],
            units=w["units"],edits=w["edits"],hyp=w["recognized"],same_speaker=match["camp_hit"],
            cosine=match["camp_cosine"],joint=aligned and exact,endpoint=counterpart,
            repeat_same=None if not counterpart else w["sha256"]==counterpart,
            generated=clip["started"],synth_seconds=clip["seconds"],speech_seconds=w["seconds"],read_seconds=v["seconds"]))
    return result

def metrics(items):
    assert items and len({r["speaker"] for r in items})==len(items)
    out={"condition":items[0]["condition"],"n":len(items)}
    for col in ("units","edits","errors","same_speaker","recovered","joint"):out[col]=sum(r[col] for r in items)
    out["wer"]=out["edits"]/out["units"]
    out["exact_text"]=sum(not r["edits"] for r in items)
    out["mean_seconds"]=math.fsum(r["duration"] for r in items)/len(items)
    out["comparisons"]=sum(r["endpoint"] is not None for r in items)
    out["identical"]=sum(r["repeat_same"] is True for r in items)
    return out

def impacts(cases):
    pool=[{r["condition"]:r for r in group} for group in cases.values()]
    assert len(pool)==73
    for s in pool:
        assert set(s)==set(CODES)
        for key in ("id","speaker","seed","prompt","truth","units","processed","target_id"):
            assert len({r[key] for r in s.values()})==1,key
    summaries=[];contrasts=[]
    for j,key in enumerate(("reference_case","target_case","target_period")):
        cells=[(k,k[:j]+"1"+k[j+1:]) for k in CODES if k[j]=="0"]
        blocks=[]
        for item in pool:
            blocks.append((sum(item[b]["edits"]-item[a]["edits"] for a,b in cells),4*item["000"]["units"]))
        for a,b in cells:
            units=sum(r[a]["units"] for r in pool)
            d=sum(r[b]["edits"]-r[a]["edits"] for r in pool)
            contrasts.append(dict(factor=key,first=a,second=b,pairs=len(pool),words=units,delta_edits=d,delta_wer=d/units,
                         improved=sum(r[b]["edits"]<r[a]["edits"] for r in pool),
                         worse=sum(r[b]["edits"]>r[a]["edits"] for r in pool)))
        den=sum(x[1] for x in blocks);d=sum(x[0] for x in blocks)
        rng=random.Random(2025);sim=[]
        for _ in range(5000):
            sample=rng.choices(blocks,k=len(blocks))
            sim.append(sum(x[0] for x in sample)/sum(x[1] for x in sample))
        sim.sort()
        summaries.append(dict(factor=key,pairs=len(pool)*4,speakers=len(pool),delta_edits=d,words=den,delta_wer=d/den,
                          low=sim[124],high=sim[4874],people_down=sum(x<0 for x,t in blocks),
                          people_up=sum(x>0 for x,t in blocks)))
    return summaries,contrasts

def compile_factor(build):
    from lab.summarize import to_csv
    if not all(build.need(build.root/"factor"/s/"complete.json") for s in STAGES):return
    tasks,stages,log=collect(build)
    actual=get_rows(build,tasks,stages)
    by=defaultdict(list);examples={}
    for r in actual:
        by[r["id"]].append(r)
        examples.setdefault(r["corpus"],r["id"])
    cases={uid:sorted(rows,key=lambda v:v["condition"]) for uid,rows in by.items()}
    groups=[metrics([v for v in actual if v["condition"]==k]) for k in CODES]
    if not build.partial:assert sum(q["comparisons"] for q in groups)==146
    factors,pairs=impacts(cases)
    to_csv(build.out/"f5-factor-records.csv",actual)
    to_csv(build.out/"f5-factor-conditions.csv",groups)
    to_csv(build.out/"f5-factor-effects.csv",factors)
    to_csv(build.out/"f5-factor-contrasts.csv",pairs)
    build.meta["factor"]=dict(speakers=len(cases),observations=len(actual),groups=groups,factors=factors,pairs=pairs,
                              examples=list(examples.values()),cases=cases,history=log)
