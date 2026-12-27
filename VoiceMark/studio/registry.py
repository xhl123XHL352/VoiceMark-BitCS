"""Optional local label libraries. These decisions never change the audio or benchmark labels."""
from collections import Counter
from itertools import combinations
import json,math,re
from studio.decision import LABELS,WORDS,THRESHOLD,validate_bits,by_group,bits_apart

BUDGET=.03
MAX_SIZE=100

def prepare(labels):
    if not isinstance(labels,list) or not 1<=len(labels)<=MAX_SIZE:
        raise ValueError("请提供 1 至 100 个登记标签。")
    codes={}
    unique=set()
    for row in labels:
        if not isinstance(row,dict) or set(row)!={"name","bits"}:raise ValueError("每项仅包含 name 和 bits。")
        name=row["name"]
        if not isinstance(name,str) or name.strip()!=name or not (1<=len(name)<=40) or not name.isprintable():
            raise ValueError("标签名需为 1 至 40 个可显示字符，首尾不能留空。")
        b=validate_bits(row["bits"])
        if b in codes or name.casefold() in unique:
            raise ValueError("名称或 16 位编号重复。")
        codes[b]=name
        unique.add(name.casefold())
    return codes

def ball(r):return sum(math.comb(16,i) for i in range(r+1))

def describe(codes):
    """Choose an integer radius using only label geometry. No speech input is inspected."""
    n=len(codes)
    sep=min((bits_apart(a,b) for a,b in combinations(codes,2)),default=None)
    max_r=(sep-1)//2 if sep else 16
    r=max(i for i in range(max_r+1) if n*ball(i)<=BUDGET*65536)
    return dict(n=n,minimum=sep,disjoint_radius=max_r if sep else None,budget=BUDGET,
                radius=r,strings=n*ball(r),denominator=65536,threshold=THRESHOLD)

def nearest(codes,pred):
    validate_bits(pred)
    words=tuple(codes)
    dist=[by_group(pred,w) for w in words]
    bits=[bits_apart(pred,w) for w in words]
    a,b=min(dist),min(bits)
    return dict(group_distance=a,group_ties=dist.count(a),group_code=words[dist.index(a)],
                bit_distance=b,bit_ties=bits.count(b),bit_code=words[bits.index(b)] if bits.count(b)==1 else None)

def rules(info,sc,d):
    if type(sc) not in (int,float) or not math.isfinite(sc) or not 0<=sc<=1:raise ValueError("分数须在 0 到 1 内。")
    gate=sc>=THRESHOLD
    def pick(r):return d["bit_code"] if gate and d["bit_distance"]<=r else None
    return dict(demo=d["group_code"] if gate and d["group_distance"]<10 else None,
                nearest=d["bit_code"] if gate else None,bit0=pick(0),bit1=pick(1),bit2=pick(2),adaptive=pick(info["radius"]))

def inspect_for(codes,info,pred,score):
    d=nearest(codes,pred)
    vote=rules(info,score,d)
    gate=score>=THRESHOLD
    reason="low" if not gate else "tie" if d["bit_ties"]>1 else "far" if d["bit_distance"]>info["radius"] else "accepted"
    return dict(pred=pred,score=score,gate=gate,**d,reason=reason,
                votes=vote,labels={key:codes.get(word) for key,word in vote.items()})

def inspect(labels,readings):
    codes=prepare(labels)
    if not isinstance(readings,list) or not 1<=len(readings)<=6:
        raise ValueError("每次核对 1 至 6 条读数。")
    settings=describe(codes)
    items=[]
    for observation in readings:
        if not isinstance(observation,dict) or set(observation)!={"score","pred"}:
            raise ValueError("读数需包含 score 和 pred。")
        items.append(inspect_for(codes,settings,observation["pred"],observation["score"]))
    return dict(settings=settings,results=items)
