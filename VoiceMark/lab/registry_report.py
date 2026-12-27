"""Analyse the 100-label experiment separately from both the ten-label and closed-set tasks."""
from pathlib import Path
from collections import defaultdict,Counter
from lab.registry_run import checked,assets,validate,PLAN,ORDER
from lab.scale import prior
from lab.trial import read,sha
from lab.statistics_vm import cluster_delta,outcome,METRICS,COLUMNS,summary
from studio.registry import prepare,describe,inspect_for,nearest,ball
from vmkit.common import code_fingerprint
METHODS=("demo","nearest","bit0","bit1","bit2","adaptive")

def aggregate(items,codes):
    assert len(items)==3000 and len({v["id"] for v in items})==1000
    observations=[]
    for r in items:
        result={k:outcome(r["choices"][k],r["truth"]) for k in METHODS}
        observations.append((r,result))
    counts={k:{column:sum(r["kind"]==kind and d[k]==val for r,d in observations)
                     for column,(kind,val) in zip(COLUMNS,METRICS)} for k in METHODS}
    for result in counts.values():assert sum(result[k] for k in COLUMNS[2:])==1000
    assert counts["bit1"]==counts["adaptive"]
    examples={}
    for tag,test in [
        ("corrected",lambda r,d:r["kind"]=="unknown" and d["demo"]=="wrong" and d["adaptive"]=="reject"),
        ("smaller",lambda r,d:r["kind"]=="unknown" and d["bit2"]=="wrong" and d["adaptive"]=="reject"),
        ("cost",lambda r,d:d["demo"]=="hit" and d["adaptive"]=="reject"),
        ("near",lambda r,d:r["kind"]=="unknown" and d["adaptive"]=="wrong" and r["truth"]==r["pred"]),
        ("new_error",lambda r,d:d["demo"]!="wrong" and d["adaptive"]=="wrong"),
        ("hit",lambda r,d:d["adaptive"]=="hit")]:
        example=next((r for r,d in observations if test(r,d)),None)
        if example:examples[tag]=example
    unknown=[r for r in items if r["kind"]=="unknown"]
    neighborhood=[nearest(codes,r["truth"])["bit_distance"] for r in unknown]
    intervals={first:{k:cluster_delta(observations,*m,before=first,after="adaptive") for k,m in zip(COLUMNS,METRICS)}
                  for first in ("demo","bit2")}
    people={r["speaker"] for r in items}
    assert len(people)==100
    return dict(n=1000,speakers=len(people),counts=counts,ci=intervals,examples=examples,
               true_within1=sum(d<=1 for d in neighborhood),true_within2=sum(d<=2 for d in neighborhood),
               true_collision=sum(v["truth"]==v["pred"] and v["result"]=="wrong" for v in unknown),
               conditions={k:summary([v for v in items if v["kind"]==k]) for k in ("clean","registered","unknown")})

def compile_registry(build):
    from lab.summarize import to_csv
    where=build.root/"registry100"
    if not build.need(where/"complete.json"):return
    labels,source=checked();codes=prepare(labels)
    info=describe(codes)
    refs={v["id"]:v for v in build.rows if v["bucket"]=="direct" and v["corpus"]=="vctk" and v["kind"]=="clean"}
    data,_=prior(where)
    cfg=read(where/"protocol.json")
    assert cfg["code"]==assets() and cfg["labels"]==info and cfg["components"]==code_fingerprint()
    assert cfg["count"]==len(source)==len(data)==1000 and cfg["files"]==6000 and cfg["order"]==ORDER
    groups=defaultdict(list);raw=[];results=[];paired=[]
    for i,(record,item) in enumerate(zip(data,source)):
        validate(record,item,i,where,build.full)
        uid=item["id"]
        if build.full:assert read(where/"rows"/(uid+".json"))==record
        assert refs[uid]["source_sha256"]==record["input_sha256"] and record["traces"][0]["file_sha256"]==refs[uid]["sha256"]
        for v in record["traces"]:
            key=v["kind"];kind=key.removeprefix("opus_");chain="opus" if key!=kind else "raw"
            choice=inspect_for(codes,info,v["pred"],v["score"])
            votes=choice["votes"]
            r=build.add("registry","registry100",Path("registry100")/v["file"],record,
                  group="vctk100",chain=chain,kind=kind,family="registry100",
                  truth=v["truth"],pred=v["pred"],score=v["score"],src=v["file_sha256"],
                  duration=v["samples"]/16000,source_sha256=record["input_sha256"],si_snr_db=v.get("si_snr_db"),
                  item_seconds=record["seconds"],time=record["started"],old=votes["demo"],new=votes["adaptive"],
                  previous=outcome(votes["demo"],v["truth"]),result=outcome(votes["adaptive"],v["truth"]),
                  bit_distance=choice["bit_distance"],bit_ties=choice["bit_ties"],group_distance=choice["group_distance"],
                  group_ties=choice["group_ties"],choices=votes,decision_reason=choice["reason"])
            groups[chain].append(r)
            raw.append({**{k:t for k,t in r.items() if k!="choices"},**votes})
    stats={key:aggregate(rows,codes) for key,rows in groups.items()}
    assert set(stats)=={"raw","opus"}
    for chain,report in stats.items():
        for rule,counts in report["counts"].items():
            results.append(dict(chain=chain,rule=rule,n=report["n"],**counts))
        for base,metrics in report["ci"].items():
            for name,entry in metrics.items():paired.append(dict(chain=chain,before=base,after="adaptive",metric=name,**entry))
    build.meta["registry"]=dict(settings=info,labels=labels,design=read(PLAN),groups=stats,environment=cfg["environment"],
                                bit2_space=len(codes)*ball(2),records=len(raw))
    to_csv(build.out/"registry-observations.csv",raw)
    to_csv(build.out/"registry-metrics.csv",results)
    to_csv(build.out/"registry-intervals.csv",paired)
