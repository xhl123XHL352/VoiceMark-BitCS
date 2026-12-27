"""Link the supplemental AudioSeal reads to distinct audio and to their exact prompts."""
from collections import defaultdict,Counter
from pathlib import Path
import math,statistics
from lab.audioseal_work import (ROOT,STEPS,DEMO,ASSETS,EXTRA,read,read_jsonl,prior,jobs,check_row,sha,
                              sources,utterances)
from lab.audioseal_run import JOBS

def check_history(home,required):
    index=home/"logs/runs.jsonl"
    records=read_jsonl(index)
    successful=set();seen=set();failed=[];paused=[]
    for item in records:
        command=[x.replace("\\","/") for x in item["command"]]
        step=command[7]
        kind,n=JOBS[step]
        assert command==["-B","-X","utf8","-u","{PROJECT}/lab/stage.py",kind,"lab.audioseal_work",step,
                        "--out","{OUT}","--threads",str(n)]
        file=home/item["log"]
        assert file.resolve().parent==(home/"logs").resolve() and file not in seen
        seen.add(file)
        assert sha(file)==item["log_sha256"] and item["seconds"]>0 and item["start"]<=item["end"]
        assert sha(ROOT/"lab/stage.py")==item["worker_sha256"] and sha(ROOT/"lab/audioseal_work.py")==item["script_sha256"]
        if item["exit"]==0:
            if step=="paired":assert "write" in successful
            if step=="replay":assert {"s4","s5"}.issubset(successful)
            token=f"Complete {step} {STEPS[step]} {sha(home/step/'results.jsonl')}"
            assert token in file.read_text(encoding="utf8")
            successful.add(step)
        elif item["exit"]==75:paused.append(item["log"])
        else:failed.append(item["log"])
    assert set(required).issubset(successful)
    if set(required)==set(STEPS):assert seen==set((home/"logs").glob("*.txt"))
    batch_log=home/"batches.jsonl"
    segments=read_jsonl(batch_log) if batch_log.is_file() else []
    invoked={item["log"]:item for item in records}
    linked=set();sizes={}
    for seg in segments:
        run=invoked[seg["log"]]
        name=seg["stage"]
        assert name in ("write","paired") and run["command"][7]==name and seg["status"]==run["exit"]
        assert seg["log"] not in linked and seg["started"]<=run["start"]<=run["end"]<=seg["ended"]
        linked.add(seg["log"])
        assert seg["source"]==sha(ROOT/"lab/audioseal_batches.py") and seg["worker"]==run["script_sha256"]
        if name in sizes:assert seg["begin"]==sizes[name]
        assert 0<=seg["begin"]<=seg["completed"]<=STEPS[name] and seg["block"]>=2 and seg["reserve"]>=0
        sizes[name]=seg["completed"]
        if seg["status"]==75:
            assert seg["reason"] in ("block","memory") and seg["completed"]>seg["begin"]
            if seg["reason"]=="memory":assert seg["available"]<seg["reserve"]
        if seg["status"]==0:assert seg["completed"]==STEPS[name]
    return dict(completed=sorted(successful.intersection(required)),failed=failed,paused=paused,
                bounded=len(segments),segmented_rows=sizes)

def load(build,step):
    top=build.root/"audioseal"/step
    data,_=prior(top)
    cfg=read(top/"protocol.json")
    tasks=jobs(build.root,step)
    assert len(data)==len(tasks)==cfg["count"]==STEPS[step]
    assert cfg["stage"]==step and cfg["threads"]==JOBS[step][1]==cfg["environment"]["threads"]
    assert cfg["code"]==sources() and cfg["weights"]==ASSETS and cfg["environment"]["device"]=="cpu"
    if build.full:
        for file,h in ASSETS.items():assert sha(EXTRA/file)==h
        assert len(list((top/"rows").glob("*.json")))==len(tasks)
    for r,j in zip(data,tasks):
        check_row(build.root,j,r,step,build.full)
        if build.full:assert read(top/"rows"/(j["key"]+".json"))==r
    return data

def combinations(n):return n*(n-1)//2

def counts(corpus,role,items):
    tied=Counter(r["pred"] for r in items)
    within=Counter((r["pred"],r["speaker"]) for r in items)
    pairs=sum(combinations(n) for n in tied.values())
    against=pairs-sum(combinations(n) for n in within.values())
    total=combinations(len(items))
    different=total-sum(combinations(n) for n in Counter(r["speaker"] for r in items).values())
    mode=max(tied.values())
    common=sorted(k for k,v in tied.items() if v==mode)
    marks=role=="marked"
    return dict(corpus=corpus,role=role,n=len(items),speakers=len({t["speaker"] for t in items}),
                waves=len({x["sha256"] for x in items}),zero=sum(x["score"]==0 for x in items),
                mean_score=statistics.mean(x["score"] for x in items),distinct=len(tied),mode_n=mode,
                modes=len(common),first_mode=common[0],same_pairs=pairs,all_pairs=total,cross_same=against,cross_total=different,
                exact=sum(r["truth"]==r["pred"] for r in items) if marks else None,
                correct=sum(sum(x==y for x,y in zip(r["truth"],r["pred"])) for r in items) if marks else None)

def paired(build,write,data):
    from lab.summarize import to_csv
    known={v["id"]:v for v in write}
    refs={v["id"]:v for v in build.rows if v["bucket"]=="open" and v["chain"]=="raw" and
                                     v["kind"]=="clean" and v["corpus"] in ("dev-clean","dev-other")}
    assert len(known)==len(refs)==730
    for row in data:
        uid=row["id"];ref=refs[uid]
        assert known[uid]["prompt"]==ref["sha256"]
        assert row["corpus"]==ref["corpus"] and row["speaker"]==ref["speaker"]
        row["source_row"]=ref["row"]
        if row["role"]=="marked":
            row["write_time"]=known[uid]["started"]
            row["write_seconds"]=known[uid]["seconds"]
    groups=[]
    for name in ("dev","dev-clean","dev-other"):
        for role in ("clean","marked"):
            rows=[r for r in data if (name=="dev" or r["corpus"]==name) and r["role"]==role]
            groups.append(counts(name,role,rows))
    freq=defaultdict(list)
    for r in data:freq[r["role"],r["pred"]].append(r)
    rank=sorted([k for role,k in freq if role=="clean"],key=lambda x:(-len(freq["clean",x]),x))
    examples=[]
    for value in rank:
        members=freq["clean",value]
        ref=members[0]
        for other in members[1:]:
            if other["sha256"]!=ref["sha256"] and other["speaker"]!=ref["speaker"]:
                examples=[ref,other]
                break
        if examples:break
    chosen={v["id"] for v in examples}
    sample=[r for r in data if r["id"] in chosen]
    to_csv(build.out/"audioseal-pairs.csv",data)
    to_csv(build.out/"audioseal-counts.csv",groups)
    to_csv(build.out/"audioseal-candidates.csv",[dict(role=role,pred=word,n=len(v),speakers=len({x["speaker"] for x in v}),
               unique_audio=len({x["sha256"] for x in v}),zero=sum(x["score"]==0 for x in v))
               for (role,word),v in sorted(freq.items())])
    return dict(groups=groups,examples=sample,counts={v:len(freq["clean",v]) for v in rank})

def sensitivity(build,more,readings):
    from lab.summarize import to_csv
    base=utterances(build.root)["main"]
    actual={r["id"]:r for r in build.rows if r["bucket"]=="suite" and r["method"]=="AudioSeal" and r["run"]=="cosy_controls"}
    assert len(actual)==len(base)==8
    digest=read(DEMO/"index.json")["sha256"]
    decoded={r["key"]:r for r in readings}
    assert len(decoded)==len(readings)==51
    table=[]
    for item in [*base,*more]:
        uid=item["id"];origin=actual[uid]
        v=decoded[item["key"]]
        p=decoded[item["arm"]+"_prompt_"+uid]
        assert v["sha256"]==item["sha256"] and v["file"]==item["file"]
        assert p["sha256"]==item["prompt"] and p["file"]==item["prompt_file"]
        assert item["target"]==origin["target"] and item["seed"]==origin["seed"]
        assert item["ref_text"]==origin["ref_text"] and item["truth"]==origin["truth"]
        primary=item["arm"]=="w3" and item["threads"]==4
        if primary:assert origin["prompt"]==p["sha256"] and origin["sha256"]==v["sha256"]
        table.append(dict(id=uid,speaker=item["speaker"],arm=item["arm"],threads=item["threads"],source_row=origin["row"],
                      primary=primary,truth=item["truth"],seed=item["seed"],target=item["target"],ref_text=item["ref_text"],
                      prompt=item["prompt"],prompt_file=item["prompt_file"],prompt_score=p["score"],prompt_pred=p["pred"],
                      prompt_matches_archive=item["prompt"]==digest[uid],sha256=item["sha256"],file=item["file"],
                      pred=v["pred"],score=v["score"],original_pred=origin["pred"],same_as_primary=origin["pred"]==v["pred"],
                      seconds=item["seconds"],read_seconds=v["seconds"]))
    assert len(table)==34
    by={(r["id"],r["arm"],r["threads"]):r for r in table}
    assert len(by)==34
    counts=[]
    for arm in ("w3","w4","demo"):
        for n in (4,5):
            part=[q for q in table if q["arm"]==arm and q["threads"]==n]
            counts.append(dict(arm=arm,threads=n,n=len(part),matched_prompts=sum(v["prompt_matches_archive"] for v in part),
                               prompt_correct=sum(v["prompt_pred"]==v["truth"] for v in part),
                               zero=sum(v["score"]==0 for v in part),correct=sum(v["pred"]==v["truth"] for v in part),
                               guessed=len({v["pred"] for v in part}),agree=sum(v["same_as_primary"] for v in part)))
    by_id={uid:[q for q in table if q["id"]==uid] for uid in actual}
    def changes(a,b):
        common=[]
        for uid in by_id:
            if (uid,*a) in by and (uid,*b) in by:common.append((by[(uid,*a)],by[(uid,*b)]))
        return dict(a=a[0],t=a[1],b=b[0],u=b[1],n=len(common),
          identical_prompt=sum(x["prompt"]==y["prompt"] for x,y in common),
          identical_wave=sum(x["sha256"]==y["sha256"] for x,y in common),
          identical_pred=sum(x["pred"]==y["pred"] for x,y in common))
    cross=[changes((tag,4),(tag,5)) for tag in ("w3","w4","demo")]+[changes(("w3",n),("w4",n)) for n in (4,5)]
    to_csv(build.out/"audioseal-cosy.csv",table)
    to_csv(build.out/"audioseal-sensitivity.csv",cross)
    return dict(cases=by_id,summary=counts,cross=cross,rows=len(table))

def compile_audio(build):
    home=build.root/"audioseal"
    ready=[name for name in ("paired","replay") if build.need(home/name/"complete.json")]
    if not ready:return
    branch={};required=[]
    if "paired" in ready:
        branch["paired"]=paired(build,load(build,"write"),load(build,"paired"))
        required+=["write","paired"]
    if "replay" in ready:
        branch["cosy"]=sensitivity(build,load(build,"s4")+load(build,"s5"),load(build,"replay"))
        required+=["s4","s5","replay"]
    branch["runs"]=check_history(home,required)
    build.meta["audio_controls"]=branch
