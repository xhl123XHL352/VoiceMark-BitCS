"""All counts are derived from row-level inference files. No network, no inference."""
from collections import Counter,defaultdict
from itertools import combinations
import random,math,statistics
from studio.decision import WORDS,RULES,THRESHOLD,SEPARATION,RADIUS,distances,votes

def ratio(n,d):return n/d if d else None

def summary(rows):
    positives=[r for r in rows if r["truth"] is not None]
    valid=[r for r in positives if r["pred"] is not None]
    total=sum(len(r["truth"]) for r in valid)
    correct=sum(len(r["truth"])-r["errors"] for r in valid)
    full=sum(r["truth"]==r["pred"] for r in valid)
    far=[r["far"] for r in valid if r.get("far") is not None]
    scores=[r["score"] for r in rows if r["score"] is not None]
    return dict(n=len(rows),positives=len(positives),decodable=len(valid),missing=len(positives)-len(valid),
                correct=correct,total=total,exact=full,rate=ratio(correct,total),whole=ratio(full,len(positives)),
                scores=len(scores),over=sum(s>=THRESHOLD for s in scores),
                far=statistics.mean(far) if far else None,far_n=len(far))

def outcome(pick,truth):
    return "reject" if pick is None else ("hit" if truth is not None and truth==pick else "wrong")

def match_row(r):
    kind=r["kind"]
    if kind not in ("registered","unknown","clean"):raise ValueError(kind)
    if (kind=="registered")!=(r["truth"] in WORDS) or (kind=="clean")!=(r["truth"] is None):
        raise ValueError("Invalid enrollment")
    actions=votes(r["score"],r["pred"])
    v={s:outcome(a,r["truth"]) for s,a in actions.items()}
    d,_,t,e,_,k=distances(r["pred"])
    r.update(old=actions["demo"],new=actions["bit2"],result=v["bit2"],previous=v["demo"],group_distance=d,
             bit_distance=e,group_ties=t,bit_ties=k)
    return v

METRICS=(("clean","wrong"),("unknown","wrong"),("registered","hit"),("registered","wrong"),("registered","reject"))
COLUMNS=("clean_false","unknown_false","known_hit","known_wrong","known_reject")

def cluster_delta(observations,key,outcome,replicates=5000,before="demo",after="bit2"):
    people=sorted({r["speaker"] for r,d in observations})
    if not all(people) or len(people)<2:return None
    sums=Counter();sizes=Counter();up=down=0
    for r,d in observations:
        if r["kind"]!=key:continue
        change=int(d[after]==outcome)-int(d[before]==outcome)
        sp=r["speaker"]
        sums[sp]+=change;sizes[sp]+=1
        up+=change==1
        down+=change==-1
    assert all(sizes[sp]>0 for sp in people)
    # Sample complete speakers, preserving all three conditions per utterance.
    val=[sums[s] for s in people];den=[sizes[s] for s in people]
    rng=random.Random(2025)
    num=len(people)
    ds=[]
    for i in range(replicates):
        indexes=rng.choices(range(num),k=num)
        ds.append(sum(val[j] for j in indexes)/sum(den[j] for j in indexes))
    ds.sort()
    return dict(delta=sum(val)/sum(den),p025=ds[math.ceil(.025*replicates)-1],
                p975=ds[math.ceil(.975*replicates)-1],yes_to_no=down,no_to_yes=up,
                people_up=sum(s>0 for s in val),people_down=sum(s<0 for s in val),replicates=replicates)

def compare(rows):
    by_id=defaultdict(list)
    observations=[]
    for r in rows:
        by_id[r["id"]].append(r)
        observations.append((r,match_row(r)))
    assert all(sorted(v["kind"] for v in group)==["clean","registered","unknown"] and
                  len({v["speaker"] for v in group})==1 for group in by_id.values())
    assert len(rows)==3*len(by_id)>0
    n=len(by_id)
    counts={}
    for strategy in RULES:
        nums=[sum(r["kind"]==kind and v[strategy]==verdict for r,v in observations) for kind,verdict in METRICS]
        assert sum(nums[2:])==n
        counts[strategy]=dict(zip(COLUMNS,nums))
    ci={k:cluster_delta(observations,*m) for k,m in zip(COLUMNS,METRICS)}
    gate={k:sum(r["kind"]==k and r["score"]>=.01 for r in rows) for k in ("registered","unknown","clean")}
    # Unknown true codes can be inside a registered Hamming ball even without a decoding error.
    near=[r for r in rows if r["kind"]=="unknown" and distances(r["truth"])[3]<=RADIUS]
    same=[r for r in near if r["truth"]==r["pred"]]
    failed=[r for r in rows if r["kind"]=="unknown" and r["result"]=="wrong"]
    collisions=sum(r["truth"]==r["pred"] for r in failed)
    assert collisions==sum(r["result"]=="wrong" for r in same)
    speakers={r["speaker"] for r in rows if r["speaker"]}
    examples={}
    for tag,test in [
            ("clean_fixed",lambda r:r["kind"]=="clean" and r["previous"]=="wrong" and r["result"]=="reject"),
            ("unknown_fixed",lambda r:r["kind"]=="unknown" and r["previous"]=="wrong" and r["result"]=="reject"),
            ("known_lost",lambda r:r["previous"]=="hit" and r["result"]=="reject"),
            ("known_gained",lambda r:r["previous"]!="hit" and r["result"]=="hit"),
            ("near_unknown",lambda r:r["kind"]=="unknown" and r["result"]=="wrong" and r["truth"]==r["pred"]),
            ("new_mistake",lambda r:r["previous"]!="wrong" and r["result"]=="wrong")]:
        value=next((r for r in rows if test(r)),None)
        if value:examples[tag]=value
    return dict(n=n,speakers=len(speakers) or None,counts=counts,ci=ci,gate=gate,examples=examples,
                near_unknown=len(near),exact_near=len(same),collision_false=collisions)

def domain():
    """Enumerate every possible decoder string with gate open. This is geometry, not data."""
    totals=Counter()
    hist=Counter()
    groups=Counter()
    for i in range(65536):
        b=f"{i:016b}"
        d,_,t,e,_,k=distances(b)
        hist[e]+=1;groups[d]+=1
        results=votes(1,b)
        for r,pick in results.items():totals[r]+=pick is not None
        if e<=RADIUS:assert k==1
    assert totals["bit2"]==len(WORDS)*sum(math.comb(16,c) for c in range(RADIUS+1))
    see=min(groups,key=lambda j:(abs(sum(v for s,v in groups.items() if s<=j)-totals["bit2"]),j))
    assert see==3
    return dict(minimum=SEPARATION,radius=RADIUS,denominator=65536,acceptance=dict(totals),
                bit_hist={str(k):hist[k] for k in sorted(hist)},
                numerical_hist={str(k):groups[k] for k in sorted(groups)},closest_size_radius=see)
