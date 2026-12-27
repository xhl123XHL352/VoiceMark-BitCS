"""Independent recalculation for nested book sizes, using integer digits and the linked rows."""
from collections import Counter,defaultdict
from csv import DictReader

def check_size(meta,rows,folder):
    if not meta.get("registry"):return
    from lab.verify import check
    book=meta["book_size"]
    items=book["sizes"]
    codes=[int(z["bits"],2) for z in meta["registry"]["labels"]]
    data=[v for v in rows if v["bucket"]=="registry"]
    keep={v["id"] for v in data if v["kind"]=="registered" and int(v["truth"],2) in codes[:10]}
    check(len(keep)==book["paired"]==100 and book["negative"]==1000,"固定前十项")
    check(len({v["speaker"] for v in data if v["id"] in keep})==book["speakers"],"固定子集人数")
    check([v["size"] for v in items]==list(range(10,101)),"嵌套登记库规模")
    # Check each code only against the remaining uncovered strings in the full 16-bit domain.
    missing=set(range(65536))
    def dist(x,y):
        return (abs((x&15)-(y&15))+abs((x>>4&15)-(y>>4&15))+
                abs((x>>8&15)-(y>>8&15))+abs((x>>12)-(y>>12)))
    for i,code in enumerate(codes,1):
        missing={x for x in missing if dist(x,code)>=10}
        if i<10:continue
        s=items[i-10]
        check(s["demo_space"]==65536-len(missing) and s["bit2_space"]==137*i and
              s["adaptive_space"]==(137 if i<15 else 17)*i and s["radius"]==(2 if i<15 else 1),"完整编号空间")
    # Process the raw and compressed recordings separately, without relying on the report decisions.
    counts=defaultdict(Counter)
    n=0
    with (folder/"registry-size-pairs.csv").open(encoding="utf-8-sig",newline="") as f:
        trace=iter(DictReader(f))
        for r in data:
            paired=r["id"] in keep
            if not paired and r["kind"]=="registered":continue
            x=int(r["pred"],2)
            first=close=None
            near=10
            for i,c in enumerate(codes,1):
                d=dist(x,c)
                if d<near:first=c;near=d
                if (x^c).bit_count()<=2:
                    check(close is None,"两位邻域重复")
                    close=c
                if i<10:continue
                selected={"demo":first,"bit2":close,"adaptive":close if close is not None and
                         (x^close).bit_count()<=(1 if i>14 else 2) else None,"bit0":close if close==x else None}
                if paired:
                    saved=next(trace)
                    n+=1
                    check(int(saved["row"])==r["row"] and int(saved["size"])==i and
                          all(saved[k]==r[k] for k in ("id","kind","chain")),"固定录音没有对齐")
                for method,word in selected.items():
                    if r["score"]<.01:word=None
                    chosen=f"{word:016b}" if word is not None else ""
                    counter=counts[i,r["chain"],method]
                    if paired:
                        check(saved[method]==chosen,"前缀选择有误")
                        if r["kind"]=="registered":
                            counter["known_reject" if not chosen else "known_hit" if chosen==r["truth"] else "known_wrong"]+=1
                        elif chosen:counter[r["kind"]+"_false"]+=1
                    if chosen and r["kind"]!="registered":counter["all_"+r["kind"]]+=1
        check(next(trace,None) is None and n==book["conditions"]==54600,"固定录音对照表")
    with (folder/"registry-size.csv").open(encoding="utf-8-sig",newline="") as f:
        for v in DictReader(f):
            size,chain,m=int(v["size"]),v["chain"],v["method"]
            stats=counts.pop((size,chain,m))
            cfg=items[size-10];metrics=cfg[chain][m]
            check(set(metrics)=={"clean_false","unknown_false","known_hit","known_wrong","known_reject","all_clean","all_unknown"} and
                  all(stats[k]==metrics[k]==int(v[k]) for k in metrics),"编号库增量计数")
            check(int(v["accepted_words"])==(size if m=="bit0" else cfg[m+"_space"]) and
                  v["radius"]==(str(cfg["radius"]) if m=="adaptive" else "") and
                  int(v["paired_n"])==100 and int(v["all_negatives_n"])==1000,"编号库增量分母")
    check(not counts,"缺少编号库增量统计")
