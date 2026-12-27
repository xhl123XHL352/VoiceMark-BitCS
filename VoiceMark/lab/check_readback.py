"""Check all head outputs, paired inputs and the fixed-feature crossover without loading torch."""
from array import array
from pathlib import Path
import argparse
import hashlib
import math
import re
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"core")]
from lab.readback import pin,recordings,ENDS,CONFIGS,ROLES,FOCUS,PLAN
from lab.trial import read
from vmkit.common import dump,read_jsonl,digest

HOME=ROOT/"validation/readback"
COMPARISONS=(("threads","cpu3","cpu4"),("threads","compat3","compat4"),("threads","cuda3","cuda4"),
             ("build","cpu3","compat3"),("build","cpu4","compat4"),
             ("device","compat3","cuda3"),("device","compat4","cuda4"),("original",*ENDS))

def check(ok,why):
    if not ok:raise ValueError("同文件复验不一致，"+str(why))

def source_records(folder):
    direct={};small={}
    for r in read_jsonl(folder/"signals.jsonl"):
        if r["bucket"]=="direct":
            direct.setdefault(r["id"],{})[r["kind"]]=r
        if r["bucket"]=="suite" and r["corpus"] in ("libri32","vctk12"):
            small.setdefault(r["id"],{})[r["kind"]]=r
    pool=[]
    for uid in sorted(set(direct)&set(small),key=lambda n:(direct[n]["clean"]["corpus"],n)):
        clean=direct[uid]["clean"];old=small[uid]["original"]
        written=direct[uid]["marked"];other=small[uid]["wm_identity"]
        check(clean["sha256"]==old["sha256"] and old["truth"] is clean["truth"] is None,uid)
        check(written["truth"]==other["truth"] and written["truth"],uid)
        for role,row in zip(ROLES,[clean,written,other]):
            desc=dict(id=uid,corpus=clean["corpus"],role=role,file=row["file"],sha256=row["sha256"],
                      samples=round(clean["duration"]*16000))
            pool.append((desc,row,old if role=="clean" else None))
    check(len(pool)==99 and len({v["sha256"] for v,_,_ in pool})==99,"99 个独立 WAV")
    return pool

def decision(r,n):
    heads=r["logits"]
    check(len(heads)==4 and all(len(g)==16 and all(map(math.isfinite,g)) for g in heads),"4 × 16 类")
    order=[sorted(range(16),key=g.__getitem__,reverse=True) for g in heads]
    payload="".join(format(a[0],"04b")[::-1] for a in order)
    frames=r["frame_scores"]
    check(payload==r["pred"] and n==len(frames) and all(0<=x<=1 for x in frames),"位串或逐帧分数")
    check(0<=r["score"]<=1 and abs(math.fsum(frames)/n-r["score"])<1e-6,"平均分数")
    check(re.fullmatch("[a-f0-9]{64}",r["residual_hash"]) and r["seconds"]>0,"残差摘要或时长")
    a,b=order[-1][:2]
    return dict(pred=payload,score=r["score"],gate=r["score"]>=.01,head4=a,next4=b,gap4=heads[-1][a]-heads[-1][b])

def protocol(home,name,tasks):
    folder=home/name
    cross=name.startswith("cross-")
    preset=name.removeprefix("cross-")
    m=read(folder/"protocol.json")
    done=read(folder/"complete.json")
    check(done["protocol"]==digest(folder/"protocol.json") and done["table"]==digest(folder/"results.jsonl"),name)
    check(m["inputs"]==tasks and m["cross"]==cross and m["configuration"]==preset and m["code"]==pin(),name)
    source=read(ROOT/"validation/loopback-cpu/write.json")["model"]
    check(m["weights"]==source["weights"] and m["revision"]==source["revision"],name)
    e=m["environment"]
    check(e["device"]==("cuda" if preset.startswith("cuda") else "cpu"),name)
    check(e["threads"]==int(preset[-1]),name)
    check((e["cuda_runtime"] is None)==preset.startswith("cpu"),name)
    rows=read_jsonl(folder/"results.jsonl")
    check(len(rows)==done["items"]==(4 if cross else len(tasks)),name)
    for r in rows:check(m["started"]<=r["started"]<=done["ended"],name)
    return e,rows

def fp32(file,expected,frames):
    check(digest(file)==expected and file.stat().st_size==4*frames*1024,file.name)
    a=array("f")
    a.frombytes(file.read_bytes())
    if sys.byteorder!="little":a.byteswap()
    check(all(map(math.isfinite,a)),file.name)
    return a

def residual_hash(z,s):
    v=array("f",(x-y for x,y in zip(z,s)))
    if sys.byteorder!="little":v.byteswap()
    return hashlib.sha256(v.tobytes()).hexdigest()

def measure_delta(a,b,n):
    check(len(a)==len(b)==1024*n,"特征形状")
    changed=sorted({(i%n)+1 for i,(x,y) in enumerate(zip(a,b)) if x!=y})
    return dict(maximum=max(abs(x-y) for x,y in zip(a,b)),different_frames=changed,
                rms=math.sqrt(math.fsum((x-y)**2 for x,y in zip(a,b))/len(a)))

def groups(readings,sets):
    out=[]
    for factor,a,b in COMPARISONS:
        for role in ("all",*ROLES):
            pool=[i for i,r in enumerate(sets) if role in ("all",r["role"])]
            different=[]
            for i in pool:
                x,y=readings[a][i],readings[b][i]
                different.append((x["pred"]!=y["pred"],(x["score"]>=.01)!=(y["score"]>=.01),
                       x["indices"]!=y["indices"],abs(x["score"]-y["score"])))
            p,g,s,d=zip(*different)
            out.append(dict(factor=factor,left=a,right=b,role=role,n=len(pool),changed=sum(p),gate=sum(g),
                            changed_indices=sum(s),max_score_delta=max(d)))
    return out

def analyze(home,folder,full=False):
    pool=source_records(folder)
    tasks=[job for job,row,old in pool]
    if full:check(tasks==recordings(ROOT/"records"),"与实测 WAV 绑定")
    [focus]=[i for i,r in enumerate(tasks) if r["id"]==FOCUS and r["role"]=="clean"]
    n=(tasks[focus]["samples"]+319)//320
    results={}
    meta={}
    waves={}
    for job,row,old in pool:
        waves[job["sha256"]]=dict(id=job["id"],role=job["role"],rows=[row["row"]]+([old["row"]] if old else []),
                                  truth=row["truth"],observed={})
    for name in CONFIGS:
        env,rows=protocol(home,name,tasks)
        meta[name]={k:env[k] for k in ("torch","torchaudio","device","threads","cpu","gpu")}
        results[name]=rows
        for (job,base,old),r in zip(pool,rows):
            check(all(r[k]==v for k,v in job.items()),(name,job["id"]))
            frames=(job["samples"]+319)//320
            check(len(r["indices"])==frames and all(type(i) is int and 0<=i<1024 for i in r["indices"]),name)
            check(set(r["features"])=={"encoder","semantic"} and
                  all(re.fullmatch("[a-f0-9]{64}",h) for h in r["features"].values()),name)
            value=decision(r,frames)
            waves[job["sha256"]]["observed"][name]=value
    for side in ("3","4"):
        for k in ("torch","torchaudio"):
            check(meta["compat"+side][k]==meta["cuda"+side][k],k)
    source,main,small=pool[focus]
    feature={}
    for name in ENDS:
        row=results[name][focus]
        for label,h in row["features"].items():
            feature[name,label]=fp32(home/name/(label+".f32"),h,n)
    crossover=[]
    for name in ENDS:
        env,rows=protocol(home,"cross-"+name,tasks)
        check(all(env[k]==v for k,v in meta[name].items()),name)
        check([(r["encoder"],r["semantic"]) for r in rows]==[(z,s) for z in ENDS for s in ENDS],name)
        for r in rows:
            z,s=r["encoder"],r["semantic"]
            check(residual_hash(feature[z,"encoder"],feature[s,"semantic"])==r["residual_hash"],(name,z,s))
            decision_row=decision(r,n)
            if z==s==name:
                check(all(r[k]==results[name][focus][k] for k in
                      ("frame_scores","pred","score","logits","residual_hash")),("原始组合",name))
            crossover.append(dict(reader=name,encoder=z,semantic=s,**decision_row))
    a,b=ENDS
    indices=[dict(frame=i+1,left=x,right=y) for i,(x,y) in
             enumerate(zip(results[a][focus]["indices"],results[b][focus]["indices"])) if x!=y]
    same=[]
    for name in ENDS:
        matches=[]
        for (job,base,old),r in zip(pool,results[name]):
            if name==a and job["role"]=="direct" or name==b and job["role"]=="suite":continue
            prev=old if name==a and old else base
            matches.append((r["pred"]==prev["pred"],r["score"]==prev["score"],(r["score"]>=.01)==(prev["score"]>=.01)))
        p,score,gate=zip(*matches)
        same.append(dict(config=name,n=len(matches),same_pred=sum(p),same_score=sum(score),same_gate=sum(gate)))
    detail=dict(id=FOCUS,sha256=source["sha256"],frames=n,changed_indices=indices,crossover=crossover,
                 delta={k:measure_delta(feature[a,k],feature[b,k],n) for k in ("encoder","semantic")},
                 main={name:{k:v[k]for k in ("row","pred","score")} for name,v in [(a,small),(b,main)]})
    return dict(schema=1,plan=digest(PLAN),configurations=meta,focus=detail,groups=groups(results,tasks),
                matched=same,waves=waves,n=len(tasks),utterances=len(tasks)//3)

def verify(home=HOME,folder=ROOT/"data",full=False):
    computed=analyze(home,folder,full)
    check(computed==read(home/"summary.json"),"复验汇总")
    print(f"已检查 {computed['n']} 份固定 WAV 的六种配置与八次特征交叉读取。",flush=True)
    return computed

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--folder",type=Path,default=HOME)
    p.add_argument("--data",type=Path,default=ROOT/"data")
    p.add_argument("--write",action="store_true")
    p.add_argument("--full",action="store_true")
    a=p.parse_args()
    if not __debug__:raise SystemExit("Please disable -O")
    if a.write:
        out=a.folder/"summary.json"
        if out.exists():raise FileExistsError("Already compiled. Run without --write for verification.")
        dump(out,analyze(a.folder,a.data,a.full))
    else:verify(a.folder,a.data,a.full)
