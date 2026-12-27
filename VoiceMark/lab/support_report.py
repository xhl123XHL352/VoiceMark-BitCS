"""Summarize repeat reads independently of the primary measurements. No additional utterances."""
from collections import defaultdict,Counter
from pathlib import Path
import json,math
from lab.support_read import ARMS,CHUNK,PLAN,inputs,files,read,sha,material,encoded,need,ROOT
from lab.statistics_vm import COLUMNS,METRICS,cluster_delta,outcome
from studio.support import support,MIN_RATIO,MAX_RANK
from studio.registry import describe,inspect_for,prepare
from studio.decision import LABELS
import hashlib

RULES=("demo","exact","radius","rank","ratio","review")
SETS=("clean","unknown","registered")
TRIALS=("dev-clean","dev-other")

def read_outputs(build,arm):
    root=build.root
    folder=root/"support"/arm
    head=read(folder/"complete.json")
    proto=read(folder/"protocol.json")
    need(head["protocol_sha256"]==sha(folder/"protocol.json") and proto["arm"]==arm and
         proto["files"]==files() and proto["block"]==CHUNK,arm)
    listing,source=inputs(root,arm)
    need(source==proto["source"] and len(listing)==head["count"]==proto["count"] and
         proto["inputs_sha256"]==hashlib.sha256(encoded(listing).encode()).hexdigest(),arm)
    need(len(head["parts"])==math.ceil(len(listing)/CHUNK),arm)
    need({p.name for p in folder.glob("*.jsonl")}=={i["file"] for i in head["parts"]},arm)
    for i,part in enumerate(head["parts"]):
        info,rows=material(folder,i,listing[i*CHUNK:i*CHUNK+CHUNK])
        need(info==part,info)
        for r in rows:
            frames=r["frame_scores"]
            need(r["seconds"]>0 and r["samples"]>0 and len(frames)>0 and
                 all(0<=f<=1 for f in frames) and abs(sum(frames)/len(frames)-r["score"])<1e-5,r["id"])
            if build.full:need(sha(root/r["file"])==r["sha256"],r["id"])
            yield r

def codes(arm):
    if arm=="registry100":
        return prepare(read(ROOT/"samples/registry100.json"))
    return {b:n for n,b in LABELS.items()}

def observed(r,old,bank,settings):
    pred=r["pred"]
    values=r["weights"]
    need(old["sha256"]==r["sha256"] and all(old[k]==r[k] for k in ("id","kind","chain","file")),r["id"])
    validate=support(pred,pred,values)
    need(validate["ratio"]==1 and validate["worst_rank"]==1,r["id"])
    votes=inspect_for(bank,settings,pred,r["score"])["votes"]
    pick=votes["adaptive"]
    check=support(pred,pick,values)
    labels=dict(demo=votes["demo"],exact=votes["bit0"],radius=pick,
                rank=pick if check and check["rank_ok"] else None,
                ratio=pick if check and check["ratio_ok"] else None,
                review=pick if check and check["retained"] else None)
    data=dict(row=old["row"],corpus=old["corpus"],id=r["id"],speaker=old["speaker"],kind=r["kind"],chain=r["chain"],
              sha256=r["sha256"],truth=old["truth"],prior_pred=old["pred"],prior_score=old["score"],
              pred=pred,score=r["score"],**labels,worst_rank=check["worst_rank"] if check else None,
              relative=check["ratio"] if check else None)
    return data,check,dict(data,weights=json.dumps(values,separators=(",",":")))

def counts(items,get):
    flag=Counter((r["kind"],outcome(get(r),r["truth"])) for r in items)
    return {k:flag[m] for k,m in zip(COLUMNS,METRICS)}

def group(items,explain,plan,radius):
    sizes=Counter(r["kind"] for r in items)
    n=len(items)//3
    need(sizes=={k:n for k in SETS} and len({(r["id"],r["kind"]) for r in items})==3*n,"paired")
    people={r["speaker"] for r in items if r["speaker"]}
    obs=[(r,{k:outcome(r[k],r["truth"]) for k in ("radius","review")}) for r in items]
    ci={m:cluster_delta(obs,*a,replicates=plan["bootstrap"],before="radius",after="review")
        for m,a in zip(COLUMNS,METRICS)}
    def accepted(r,limit):
        return r["radius"] if r["rank"] and r["relative"]>=limit else None
    curve=[dict(minimum=cut,**counts(items,lambda r:accepted(r,cut))) for cut in plan["sensitivity_minimum_ratio"]]
    calc={rc:counts(items,lambda r:r[rc]) for rc in RULES}
    near={k:sum(r["kind"]=="unknown" and r["truth"]==r["pred"] and r[k] is not None for r in items) for k in RULES}
    cases={}
    for r,v in obs:
        name=None
        if r["kind"]=="unknown" and v["radius"]=="wrong":
            if r["review"]:name="remaining"
            elif r["truth"]==r["pred"]:name="near"
        if r["kind"]=="registered" and v["radius"]=="hit":
            if v["review"]=="reject":name="lost"
            elif r["pred"]!=r["truth"]:name="recovered"
        if name and name not in cases:cases[name]=dict(r,detail=explain[r["row"]])
    return dict(n=n,speakers=len(people) or None,radius=radius,counts=calc,intervals=ci,curve=curve,
                correct_unknown_claimed=near,cases=cases,
                original_agree=sum(r["prior_pred"]==r["pred"] for r in items),
                gate_changed=sum((r["prior_score"]>=.01)!=(r["score"]>=.01) for r in items),
                max_score_change=max(abs(r["prior_score"]-r["score"]) for r in items))

def compile_support(build):
    from lab.summarize import to_csv
    plan=read(PLAN)
    need(plan["minimum_ratio"]==MIN_RATIO and plan["rank"]==MAX_RANK and plan["seed"]==2025,"plan")
    prior={r["file"]:r for r in build.rows if r["bucket"] in ("registry","open") or r["family"]=="f5trio"}
    observations=[]
    lookup={}
    parts=defaultdict(list)
    arms={}
    for arm,goal in ARMS.items():
        folder=build.root/"support"/arm
        if not build.need(folder/"complete.json"):continue
        if build.partial and arm.startswith("f5-") and not any(r["chain"]=="f5" and r["corpus"]==arm[3:] for r in prior.values()):continue
        bank=codes(arm)
        settings=describe(bank)
        need(settings["radius"]==(1 if arm=="registry100" else 2),arm)
        n=0
        for r in read_outputs(build,arm):
            old=prior.pop(r["file"])
            data,detail,row=observed(r,old,bank,settings)
            observations.append(row)
            lookup[old["row"]]=detail
            parts[old["corpus"],r["chain"]].append(data)
            n+=1
        need(n==goal,arm)
        arms[arm]=dict(n=n,complete_sha256=sha(folder/"complete.json"),protocol_sha256=sha(folder/"protocol.json"),
                       device=read(folder/"protocol.json")["reader"]["environment"]["device"])
    if not build.partial:need(not prior and len(observations)==16290,"support coverage")
    if not observations:return
    for c in ("raw","opus","f5"):
        if all((g,c) in parts for g in TRIALS):
            parts["dev",c]=sum((parts[k,c] for k in TRIALS),[])
    summary={}
    results=[];intervals=[];curves=[]
    for (corpus,chain),items in parts.items():
        measures=group(items,lookup,plan,1 if corpus=="vctk100" else 2)
        summary.setdefault(corpus,{})[chain]=measures
        key=dict(corpus=corpus,chain=chain,n=measures["n"],speakers=measures["speakers"],radius=measures["radius"])
        for rule,values in measures["counts"].items():
            results.append(dict(**key,rule=rule,**values,correct_unknown_claimed=measures["correct_unknown_claimed"][rule]))
        for name,interval in measures["intervals"].items():
            if interval:intervals.append(dict(**key,metric=name,**interval))
        curves.extend(dict(**key,**v) for v in measures["curve"])
    to_csv(build.out/"support-observations.csv",observations)
    to_csv(build.out/"support-metrics.csv",results)
    to_csv(build.out/"support-intervals.csv",intervals)
    to_csv(build.out/"support-ratios.csv",curves)
    build.meta["support"]=dict(rows=len(observations),groups=summary,plan=plan,arms=arms)
