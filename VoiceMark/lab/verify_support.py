"""Independent recomputation from the recorded class weights and primary WAV identifiers."""
import csv,json,math,random
from collections import Counter,defaultdict
from lab.verify import ROOT,read,check,close,digest
from studio.decision import WORDS
METHODS=("demo","exact","radius","rank","ratio","review")
COLS=("clean_false","unknown_false","known_hit","known_wrong","known_reject")
CUTS=(0,.01,.0625,.25,.5,1)

def readout(code,bank,radius,score,values):
    # Convert group bits directly to a class index using powers of two.
    def indices(word):
        return [sum(2**k for k in range(4) if word[j+k]=="1") for j in (0,4,8,12)]
    pred=indices(code)
    check(len(values)==4 and all(len(v)==16 and min(v)>=0 and max(v)<=1 and
          abs(math.fsum(v)-1)<1e-5 and v[c]==max(v) for v,c in zip(values,pred)),"分类头权重")
    distances={k:sum(a!=b for a,b in zip(k,code)) for k in bank}
    ordinary=lambda k:sum(abs(int(k[j:j+4],2)-int(code[j:j+4],2)) for j in (0,4,8,12))
    demo=min(bank,key=ordinary)
    size=min(distances.values())
    options=[k for k,d in distances.items() if d==size]
    chosen=options[0] if len(options)==1 and size<=radius and score>=.01 else None
    detail=None
    if chosen:
        heads=[]
        for i,(v,w,c) in enumerate(zip(values,indices(chosen),pred)):
            rank=sorted(v,reverse=True).index(v[w])+1
            heads.append(dict(head=i+1,decoded=c,proposed=w,weight=v[c],alternative=v[w],rank=rank,ratio=v[w]/v[c]))
        worst=max(h["rank"] for h in heads)
        support=math.prod(h["ratio"] for h in heads)
        detail=dict(proposed=chosen,heads=heads,worst_rank=worst,ratio=support,rank_ok=worst<=2,
                    ratio_ok=support>=.25,retained=worst<=2 and support>=.25)
    votes=dict(demo=demo if ordinary(demo)<10 and score>=.01 else None,exact=code if score>=.01 and code in bank else None,
               radius=chosen,rank=chosen if detail and detail["rank_ok"] else None,
               ratio=chosen if detail and detail["ratio_ok"] else None,review=chosen if detail and detail["retained"] else None)
    return votes,detail

def events(r,pick):
    if r["kind"]=="clean":return (int(pick is not None),0,0,0,0)
    if r["kind"]=="unknown":return (0,int(pick is not None),0,0,0)
    return (0,0,int(pick==r["truth"]),int(pick is not None and pick!=r["truth"]),int(pick is None))

def totals(group,method):
    return dict(zip(COLS,map(sum,zip(*(events(d,method(d)) for d in group)))))

def intervals(group):
    by=defaultdict(list)
    for d in group:by[d["speaker"]].append(d)
    if None in by:
        check(len(by)==1,"普通话说话人标注")
        return dict.fromkeys(COLS)
    per=[]
    for key in sorted(by):
        batch=by[key]
        check(len(set(Counter(d["kind"] for d in batch).values()))==1,key)
        per.append((len(batch)//3,*(sum(x) for x in zip(*(
            [u-v for u,v in zip(events(d,d["review"]),events(d,d["radius"]))] for d in batch)))))
    n=len(per)
    gen=random.Random(2025)
    cols=[[] for _ in COLS]
    for _ in range(5000):
        draw=[per[int(n*gen.random())] for _ in range(n)]
        t,*counts=map(sum,zip(*draw))
        for values,k in zip(cols,counts):values.append(k/t)
    result={}
    for i,key in enumerate(COLS):
        dist=sorted(cols[i])
        delta=[x[i+1] for x in per]
        diff=[events(d,d["review"])[i]-events(d,d["radius"])[i] for d in group]
        result[key]=dict(delta=sum(delta)/(len(group)//3),p025=dist[124],p975=dist[4874],
                         people_up=sum(z>0 for z in delta),people_down=sum(z<0 for z in delta),
                         no_to_yes=diff.count(1),yes_to_no=diff.count(-1),replicates=5000)
    return result

def verify_support(meta,rows,folder,full=False):
    s=meta.get("support")
    if not s:
        check(not meta["complete"],"未附分类权重复验")
        return
    plan=read(ROOT/"lab/support_plan.json")
    check(plan==s["plan"] and plan["minimum_ratio"]==.25 and plan["rank"]==2 and
          tuple(plan["sensitivity_minimum_ratio"])==CUTS,"复核设定")
    expected={r["row"]:r for r in rows if r["bucket"] in ("open","registry") or r["family"]=="f5trio"}
    wide=tuple(v["bits"] for v in read(ROOT/"samples/registry100.json"))
    signals=defaultdict(list)
    count=Counter()
    detail={}
    with (folder/"support-observations.csv").open(encoding="utf-8-sig",newline="") as f:
        for x in csv.DictReader(f):
            j=int(x["row"])
            primary=expected.pop(j)
            arm=primary["run"] if primary["chain"]!="f5" else "f5-"+primary["corpus"]
            count[arm]+=1
            item={k:primary[k] for k in ("row","id","corpus","kind","truth","chain","speaker","sha256")}
            check(all(x[k]==("" if v is None else str(v)) for k,v in item.items()),j)
            check(x["prior_pred"]==primary["pred"] and float(x["prior_score"])==primary["score"],j)
            item.update(prior_pred=primary["pred"],prior_score=primary["score"],pred=x["pred"],score=float(x["score"]))
            check(len(item["pred"])==16 and set(item["pred"])<={"0","1"} and 0<=item["score"]<=1,j)
            big=arm=="registry100"
            votes,d=readout(x["pred"],wide if big else WORDS,1 if big else 2,item["score"],json.loads(x["weights"]))
            check(all((x[k] or None)==v for k,v in votes.items()),j)
            rank,ratio=(d["worst_rank"],d["ratio"]) if d else (None,None)
            check((int(x["worst_rank"]) if x["worst_rank"] else None)==rank and
                  (float(x["relative"]) if x["relative"] else None)==ratio,j)
            item.update(votes,worst_rank=rank,relative=ratio)
            signals[item["corpus"],item["chain"]].append(item)
            if d:detail[j]=d
    check(dict(count)=={arm:p["n"] for arm,p in s["arms"].items()} and sum(count.values())==s["rows"],"权重分组")
    if meta["complete"]:
        check(not expected and count==plan["arms"] and s["rows"]==16290,"复验样本覆盖")
    for arm,p in s["arms"].items():
        check(plan["arms"][arm]==p["n"],arm)
        if full:
            root=ROOT/"records/support"/arm
            check(digest(root/"complete.json")==p["complete_sha256"] and digest(root/"protocol.json")==p["protocol_sha256"],arm)
            cfg=read(root/"protocol.json")
            check(cfg["reader"]["environment"]["device"]==p["device"] and
                  all(digest(ROOT/k)==h for k,h in cfg["files"].items()),arm)
    for name in ("raw","opus","f5"):
        if all((group,name) in signals for group in ("dev-clean","dev-other")):
            signals["dev",name]=signals["dev-clean",name]+signals["dev-other",name]
    check(set(signals)=={(c,ch) for c,g in s["groups"].items() for ch in g},"复验统计分组")
    tables={"metrics":[],"ratios":[],"intervals":[]}
    for (corpus,chain),items in signals.items():
        block=s["groups"][corpus][chain]
        n=len(items)//3
        speakers=len({d["speaker"] for d in items if d["speaker"]}) or None
        radius=1 if corpus=="vctk100" else 2
        key=dict(corpus=corpus,chain=chain,n=n,speakers=speakers,radius=radius)
        check(n==block["n"] and speakers==block["speakers"] and block["radius"]==radius,corpus)
        check(Counter(q["kind"] for q in items)==dict(clean=n,unknown=n,registered=n),corpus)
        check(block["original_agree"]==sum(q["pred"]==q["prior_pred"] for q in items) and
              block["gate_changed"]==sum((q["score"]>=.01)!=(q["prior_score"]>=.01) for q in items) and
              close(max(abs(q["score"]-q["prior_score"]) for q in items),block["max_score_change"]),corpus)
        for k in METHODS:
            freq=totals(items,lambda r:r[k])
            near=sum(q["kind"]=="unknown" and q["pred"]==q["truth"] and bool(q[k]) for q in items)
            check(freq==block["counts"][k] and near==block["correct_unknown_claimed"][k],corpus+" "+k)
            tables["metrics"].append(dict(**key,rule=k,**freq,correct_unknown_claimed=near))
        curve=[dict(minimum=cut,**totals(items,lambda r:r["rank"] if r["rank"] and r["relative"]>=cut else None)) for cut in CUTS]
        check(curve==block["curve"],corpus+" 权重比敏感性")
        tables["ratios"].extend(dict(**key,**v) for v in curve)
        ci=intervals(items)
        check(ci==block["intervals"],corpus+" 配对区间")
        for name,v in ci.items():
            if v:tables["intervals"].append(dict(**key,metric=name,**v))
        expected_cases={}
        for label,test in {
                "near":lambda d:d["kind"]=="unknown" and d["pred"]==d["truth"] and d["radius"] and not d["review"],
                "remaining":lambda d:d["kind"]=="unknown" and d["review"],
                "lost":lambda d:d["kind"]=="registered" and d["radius"]==d["truth"] and not d["review"],
                "recovered":lambda d:d["kind"]=="registered" and d["review"]==d["truth"] and d["truth"]!=d["pred"]}.items():
            match=next((d for d in items if test(d)),None)
            if match:expected_cases[label]=dict(match,detail=detail[match["row"]])
        check(expected_cases==block["cases"],corpus+" 历史对照示例")
    for name,values in tables.items():
        if not values:continue
        with (folder/("support-"+name+".csv")).open(encoding="utf-8-sig",newline="") as f:actual=list(csv.DictReader(f))
        check(actual==[{k:"" if v is None else str(v) for k,v in r.items()} for r in values],name)
