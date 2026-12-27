"""Post-hoc sensitivity analysis using only the saved scores and decoded messages.

Hold each label's number of accepted strings constant, independent of speech and outcomes.
The 100 rankings resolve the boundary of a discrete distance, not a bootstrap.
"""
from collections import defaultdict,Counter
import hashlib,math
from studio.decision import WORDS,distances,RADIUS
from lab.statistics_vm import COLUMNS

START=2025
SEEDS=range(START,START+100)
THRESHOLDS=(0.,.00001,.0001,.001,.005,.01,.02,.05,.1,.15,.2,.3,.4,.5,.6,.7,.8,.9,.99,1.)
CAPACITY=sum(math.comb(16,j) for j in range(RADIUS+1))

def regions():
    numeric=defaultdict(list)
    bit=Counter()
    for i in range(1<<16):
        p=format(i,"016b")
        n,target,nt,b,word,bt=distances(p)
        if n<10 and nt==1:numeric[target].append((n,p))
        if b<=RADIUS and bt==1:bit[word]+=1
    assert set(numeric)==set(WORDS)==set(bit) and all(k==CAPACITY for k in bit.values())
    specs=[]
    for label in WORDS:
        values=numeric[label]
        radius=sorted(d for d,p in values)[CAPACITY-1]
        inner=[p for d,p in values if d<radius]
        shell=[p for d,p in values if d==radius]
        assert len(inner)<CAPACITY<=len(inner)+len(shell)
        specs.append((label,radius,inner,shell))
    return specs

def choose(specs,seed):
    result={}
    detail=[]
    for target,d,main,boundary in specs:
        def order(x):
            return hashlib.sha256(f"VM-matched:{seed}:{target}:{x}".encode()).digest()
        edge=sorted(boundary,key=order)[:CAPACITY-len(main)]
        for p in (*main,*edge):
            assert p not in result
            result[p]=target
            if seed==START:detail.append(dict(word=p,label=target,distance=distances(p)[0],cutoff=d,
                              boundary=p in edge,capacity=CAPACITY,seed=seed))
    assert len(result)==CAPACITY*len(WORDS)
    return result,detail

def counts(items,pick,threshold):
    total=[0]*5
    for kind,truth,word,sc,n,b in items:
        tag=pick(word,n,b) if sc>=threshold else None
        if kind=="clean":total[0]+=int(tag is not None)
        elif kind=="unknown":total[1]+=int(tag is not None)
        else:total[4 if tag is None else 2 if tag==truth else 3]+=1
    assert sum(total[2:])*3==len(items)
    return dict(zip(COLUMNS,total))

def compile_matches(build):
    from lab.summarize import to_csv
    spec=regions()
    rows=defaultdict(list)
    for v in build.rows:
        if v["bucket"]!="open" and v["family"]!="f5trio":continue
        n,g,ng,b,h,nh=distances(v["pred"])
        item=(v["kind"],v["truth"],v["pred"],v["score"],g if n<10 else None,h if b<=2 and nh==1 else None)
        rows[v["corpus"],v["chain"]].append(item)
        if v["corpus"] in ("dev-clean","dev-other"):rows["dev",v["chain"]].append(item)
    tags=[(c,ch) for c,group in build.meta["open"].items() for ch in group]
    fixed=[];risk=[];settings=defaultdict(list)
    for seed in SEEDS:
        bank,words=choose(spec,seed)
        if words:to_csv(build.out/"matched-words.csv",words)
        for c,ch in tags:
            values=counts(rows[c,ch],lambda p,n,b:bank.get(p),.01)
            settings[c,ch].append(values)
            fixed.append(dict(corpus=c,chain=ch,seed=seed,n=len(rows[c,ch])//3,**values))
    for c,ch in tags:
        info=build.meta["open"][c][ch]
        tests=settings[c,ch]
        info["equal_size"]=dict(first=tests[0],seed=START,rotations=len(tests),
                          low={k:min(v[k] for v in tests) for k in COLUMNS},
                          high={k:max(v[k] for v in tests) for k in COLUMNS})
        sweep=[]
        for t in THRESHOLDS:
            x=counts(rows[c,ch],lambda p,n,b:n,t)
            y=counts(rows[c,ch],lambda p,n,b:b,t)
            if t==.01:assert info["counts"]["demo"]==x and info["counts"]["bit2"]==y
            if t==.5:assert info["counts"]["score50"]==x
            sweep.append(dict(t=t,demo=x,bit2=y))
            for k,v in [("demo",x),("bit2",y)]:risk.append(dict(corpus=c,chain=ch,n=info["n"],gate=t,rule=k,**v))
        info["thresholds"]=sweep
    build.meta["equal_size"]=dict(capacity=CAPACITY,total=len(WORDS)*CAPACITY,
             numeric=[dict(label=w,cutoff=d,inner=len(buf),available=len(edge),selected=CAPACITY-len(buf))
                      for w,d,buf,edge in spec])
    to_csv(build.out/"matched-sensitivity.csv",fixed)
    to_csv(build.out/"thresholds.csv",risk)
