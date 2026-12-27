"""Post-hoc, within-recording sensitivity to adding registrations in a fixed order.

No new neural inference. All 1000 negatives of each type remain valid as the codebook
grows. For the matched 3-way comparison we retain the 100 IDs whose registered code is
in the initial ten, then keep the same people, prompts, waveforms and scores at every size.
"""
from collections import Counter,defaultdict
from lab.statistics_vm import COLUMNS,METRICS,outcome
from studio.decision import by_group,bits_apart,THRESHOLD,WORDS
from studio.registry import ball,BUDGET

METHODS=("demo","bit2","adaptive","bit0")

def numeric_neighborhood(word):
    """All 4-digit hexadecimal strings whose sum of absolute differences is below ten."""
    digits=tuple(int(word[i:i+4],2) for i in range(0,16,4))
    def step(i,remaining,acc):
        if i==4:
            yield acc
            return
        x=digits[i]
        for v in range(max(0,x-remaining),min(15,x+remaining)+1):
            yield from step(i+1,remaining-abs(x-v),acc*16+v)
    yield from step(0,9,0)

def capacities(words):
    accepted=set()
    for size,word in enumerate(words,1):
        accepted.update(numeric_neighborhood(word))
        if size<10:continue
        # The first ten have min separation 5, and additions preserve it.
        r=max(i for i in range(3) if size*ball(i)<=65536*BUDGET)
        yield dict(size=size,radius=r,demo_space=len(accepted),bit2_space=size*ball(2),adaptive_space=size*ball(r))

def choices(row,words,radii):
    pred=row["pred"]
    passes=row["score"]>=THRESHOLD
    nearest_h=nearest_d=None
    d_min=64;h_min=17
    for i,word in enumerate(words,1):
        if passes:
            d=by_group(pred,word);h=bits_apart(pred,word)
            if d<d_min:nearest_d=word;d_min=d
            if h<h_min:nearest_h=word;h_min=h
            elif h==h_min:nearest_h=None
        if i>=10:
            yield i,dict(demo=nearest_d if d_min<10 else None,bit2=nearest_h if h_min<=2 else None,
                        adaptive=nearest_h if h_min<=radii[i] else None,bit0=nearest_h if not h_min else None)

def compile_size(build):
    from lab.summarize import to_csv
    registry=build.meta.get("registry")
    if not registry:return
    words=tuple(v["bits"] for v in registry["labels"])
    assert len(words)==100 and words[:10]==WORDS and registry["settings"]["minimum"]==5
    rows=[r for r in build.rows if r["bucket"]=="registry"]
    keep={v["id"] for v in rows if v["kind"]=="registered" and v["truth"] in WORDS}
    assert len(keep)==100
    people={v["speaker"] for v in rows if v["id"] in keep}
    caps=list(capacities(words))
    assert caps[0]["demo_space"]==build.meta["domain"]["acceptance"]["demo"]
    radii={v["size"]:v["radius"] for v in caps}
    counts=defaultdict(Counter)
    paired=[]
    for r in rows:
        match=r["id"] in keep
        if not match and r["kind"]=="registered":continue
        for size,votes in choices(r,words,radii):
            key=size,r["chain"]
            if size==100:
                assert all(v==r["choices"][k] for k,v in votes.items())
            if match:
                paired.append(dict(size=size,chain=r["chain"],row=r["row"],id=r["id"],kind=r["kind"],**votes))
            for method,chosen in votes.items():
                measured=outcome(chosen,r["truth"])
                if match:counts[key+(method,)][r["kind"],measured]+=1
                if r["kind"]!="registered" and chosen is not None:counts[key+(method,)]["all",r["kind"]]+=1
    table=[]
    for cap in caps:
        size=cap["size"]
        for chain in ("raw","opus"):
            row={}
            for method in METHODS:
                values=counts[size,chain,method]
                entries={k:values[f] for k,f in zip(COLUMNS,METRICS)}
                entries.update(all_clean=values["all","clean"],all_unknown=values["all","unknown"])
                assert sum(entries[k] for k in COLUMNS[2:])==len(keep)
                if size==100:
                    base=registry["groups"][chain]["counts"][method]
                    assert entries["all_clean"]==base["clean_false"] and entries["all_unknown"]==base["unknown_false"]
                table.append(dict(size=size,chain=chain,method=method,radius=cap["radius"] if method=="adaptive" else None,
                       accepted_words=cap[method+"_space"] if method!="bit0" else size,
                       paired_n=len(keep),**entries,all_negatives_n=1000))
                row[method]=entries
            cap[chain]=row
    assert len(paired)==600*len(caps)
    build.meta["book_size"]=dict(paired=len(keep),speakers=len(people),negative=1000,conditions=len(paired),sizes=caps)
    to_csv(build.out/"registry-size.csv",table)
    to_csv(build.out/"registry-size-pairs.csv",paired)
