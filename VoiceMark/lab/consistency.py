"""Flag shared WAVs, repeated readouts and wall-time extremes without excluding records."""
import math,statistics
from collections import Counter,defaultdict

def detector(v):
    if v["status"]=="signal_only":return None
    if v["method"] in ("Original","SpeechTokenizer"):return "VoiceMark"
    return v["method"]

def slim(v):
    return {k:v[k] for k in ("row","bucket","corpus","id","method","engine","kind","chain","status","truth","pred","score","sha256")}

def summarise(rows):
    pairs=defaultdict(list);scores=defaultdict(list);preds=defaultdict(list)
    timegroups=defaultdict(dict)
    missing=[]
    for v in rows:
        h=v["sha256"]
        pairs[h].append(v)
        model=detector(v)
        if v["status"]!="decoded":missing.append(slim(v))
        if v["score"] is not None:scores[model,v["score"]].append(v)
        if v["family"]=="clone" and v["pred"] is not None:
            preds[v["run"],v["method"],v["pred"]].append(v)
        for field,name in [("item_seconds","synthesis" if v["bucket"]=="expanded" else "item"),
                           ("read_seconds","reader")]:
            elapsed=v.get(field)
            if elapsed is None:continue
            assert math.isfinite(elapsed) and elapsed>0
            per=timegroups[v["run"],name]
            key=(v["id"],v["kind"] if name!="item" else "")
            if key in per:
                assert per[key]["seconds"]==elapsed
                continue
            per[key]=dict(row=v["row"],id=v["id"],kind=key[1],seconds=elapsed)
    repeated=[];conflicts=[];gates=[];cross_id=0
    for sha,values in pairs.items():
        if len(values)<=1:continue
        known=defaultdict(list)
        for v in values:
            if detector(v):known[detector(v)].append(v)
        different=any(len({x["pred"] for x in group})>1 for group in known.values())
        opposite=len({r["score"]>=.01 for r in known.get("VoiceMark",[]) if r["score"] is not None})>1
        multi=len({r["id"] for r in values})>1
        cross_id+=int(multi)
        ids=[r["row"] for r in values]
        if different:conflicts.append(ids)
        if opposite:gates.append(ids)
        for v in values:
            repeated.append(dict(**slim(v),detector=detector(v),copies=len(ids),multiple_id=multi,
                                 pred_disagrees=different,gate_disagrees=opposite))
    exact=[];match_no=0;score_ties=0;special=0
    for (name,sc),values in scores.items():
        if len({v["sha256"] for v in values})<=1:continue
        match_no+=1
        score_ties+=len(values)
        special+=int(sc in (0.,1.))
        for v in values:exact.append(dict(group=match_no,detector=name,score_hex=float(sc).hex(),**slim(v)))
    same_bits=[];grp=0
    for k,values in preds.items():
        if len(values)<2:continue
        grp+=1
        for v in values:same_bits.append(dict(group=grp,prompt=v["prompt"],**slim(v)))
    stats=[];tails=[]
    for (run,field),lookup in timegroups.items():
        ordered=sorted(lookup.values(),key=lambda x:x["seconds"])
        count=len(ordered)
        greatest=ordered[-1]
        stats.append(dict(run=run,field=field,n=count,median=statistics.median(v["seconds"] for v in ordered),
                          p95=ordered[math.ceil(.95*count)-1]["seconds"],
                          p99=ordered[math.ceil(.99*count)-1]["seconds"],
                          maximum=greatest["seconds"],max_row=greatest["row"],max_id=greatest["id"]))
        for rank,v in enumerate(reversed(ordered),1):
            if rank<=10 or v["id"]=="p268_327":tails.append(dict(run=run,field=field,rank=rank,n=count,**v))
    meta=dict(n=len(rows),files=len(pairs),shared_groups=sum(len(x)>1 for x in pairs.values()),
              shared_rows=len(repeated),multiple_ids=cross_id,conflicting_reads=conflicts,conflicting_gates=gates,
              exact_score_groups=match_no,exact_score_rows=score_ties,zero_or_one=special,
              repeated_clone_groups=grp,repeated_clone_rows=len(same_bits),missing=dict(Counter(t["status"] for t in missing)),
              timing=stats,example_duration=next((v for v in tails if v["run"]=="vctk" and v["id"]=="p268_327"),None))
    return meta,{"same-wave":repeated,"same-score":exact,"same-clone-bits":same_bits,"timing-extremes":tails,"no-reading":missing}

def compile_checks(build):
    from lab.summarize import to_csv
    counts,tables=summarise(build.rows)
    build.meta["consistency"]=counts
    for key,table in tables.items():to_csv(build.out/(key+".csv"),table)
    to_csv(build.out/"timing.csv",counts["timing"])
