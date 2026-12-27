"""Independent re-count from the public audio index and the two transcript CSVs."""
from collections import defaultdict
import csv,math,json,wave
from lab.verify import ROOT,check,content_edits,read,digest,close

def spelled(t):
    import re
    return re.findall(r"[A-Z0-9]+",t.replace("'","").replace("’","").upper())

def show(v):
    return "'"+v if isinstance(v,str) and v[:1] in ("=","+","-","@","\r","\t") else str(v)

def verify_second(meta,rows,folder,full):
    second=meta.get("second_asr")
    if not second:
        check(not meta["complete"],"缺少第二套转写")
        return
    armset=second["arms"]
    design=ROOT/"lab/second_asr_plan.json"
    sizes=read(design)["included"]
    check(set(armset)<=set(sizes) and second["plan"]==digest(design),"第二套转写范围")
    check(second["model"]=="base.pt" and second["weights"]=="ed3a0b6b1c0edf879ad9b11b1af5a0e6ab5db9205f891f668f8b0e6c6326e34e"
          and second["settings"]==dict(language="en",task="transcribe",fp16=False,
                                      temperature=0,condition_on_previous_text=False),"多语模型设置")
    check(not meta["complete"] or (set(armset)==set(sizes) and
          second["observations"]==13660 and len(second["groups"])==26),"复核语料未完成")
    raw={}
    for key,info in armset.items():
        check(key in sizes and info["count"]==sizes[key],"复核批次 "+key)
        if not full:continue
        path=ROOT/"records/second_asr"/key
        check(all(digest(path/name)==info[field+"_sha256"] for name,field in
                  [("complete.json","complete"),("protocol.json","protocol"),("results.jsonl","table")]),key)
        ready,settings=read(path/"complete.json"),read(path/"protocol.json")
        check(ready["count"]==sizes[key] and ready["protocol_sha256"]==info["protocol_sha256"] and
              ready["table_sha256"]==info["table_sha256"] and settings["arm"]==key and
              settings["environment"]["device"]==info["device"] and
              settings["weights"]==second["weights"] and settings["settings"]==second["settings"],key)
        with (path/"results.jsonl").open(encoding="utf8") as f:
            for n,line in enumerate(f,1):
                item=json.loads(line)
                check(item["item"]==n and item["seconds"]>0 and item["started"]<=item["ended"],key)
                raw[key,n]=item
    groups=defaultdict(list)
    refs={}
    for r in rows:
        allowed=r["bucket"] in ("expanded","suite") and r.get("asr") is not None and r["corpus"]!="mandarin"
        if not allowed:
            check("alt_asr" not in r and "upper_alt_asr" not in r,r["id"])
            continue
        for prefix in (["","upper_"] if "upper_wave" in r else [""]):
            suite=r["bucket"]=="suite"
            key="suite" if suite else r["corpus"].replace("dev-","upper-") if prefix else r["corpus"]
            if key not in armset:
                check(prefix+"alt_asr" not in r,r["id"])
                continue
            slot=r[prefix+"alt_item"]
            index=key,slot
            check(1<=slot<=sizes[key] and index not in refs,str(index))
            a,b,goal=(r[prefix+t] for t in ("asr","alt_asr","target"))
            units,words,e=content_edits(goal,a,False)
            _,words2,e2=content_edits(goal,b,False)
            kind=("marked" if r["truth"] is not None else "clean") if suite else r["kind"]
            same=spelled(a)==spelled(b)
            h=r["upper_wave" if prefix else "sha256"]
            duration=r[prefix+"alt_duration"]
            scorekey="upper_edits" if prefix else ("edits" if suite else "asr_edits")
            countkey="upper_units" if prefix else ("words" if suite else "asr_units")
            check(0<duration and math.isfinite(duration) and (units,e)==(r[countkey],r[scorekey]) and
                  (e2,words2,same)==tuple(r[prefix+"alt_"+k] for k in ("edits","words","same")),r["id"])
            if full:
                rec=raw.pop(index)
                check((rec["file"],rec["sha256"],rec["transcript"])==(r[prefix+"file"],h,b),str(index))
                check(close(duration,rec["frames"]/rec["sample_rate"]),str(index))
                with wave.open(str(ROOT/"records"/rec["file"])) as wf:
                    check(wf.getframerate()==rec["sample_rate"] and wf.getnframes()==rec["frames"],h)
            item=dict(arm=key,corpus=r["corpus"],kind=kind,row=r["row"],id=r["id"],item=slot,
                      sha256=h,duration=duration,units=units,main_edits=e,second_edits=e2,main_words=words,
                      second_words=words2,same=same,target=goal,main=a,second=b)
            refs[index]=item
            groups[key,r["corpus"],kind].append(item)
    check(not raw and len(refs)==second["observations"]==sum(sizes[k] for k in armset),"复核覆盖")
    with (folder/"second-transcripts.csv").open(encoding="utf-8-sig",newline="") as f:
        for line in csv.DictReader(f):
            ix=(line["arm"],int(line["item"]))
            check(ix in refs and line=={k:show(t) for k,t in refs.pop(ix).items()},"两份转写逐行表 "+str(ix))
    check(not refs,"逐行表有缺失")
    with (folder/"second-asr.csv").open(encoding="utf-8-sig",newline="") as f:
        table=list(csv.DictReader(f))
    check(len(table)==len(groups)==len(second["groups"]),"复核分组")
    for t,line in zip(second["groups"],table):
        check(line=={k:str(v) for k,v in t.items()},"复核统计 CSV")
        block=groups.pop((t["arm"],t["corpus"],t["kind"]))
        largest=max(block,key=lambda v:(v["main_edits"],-v["row"]))
        check(t["example"]==largest["row"] and t["example_wave"]==largest["sha256"] and
              t["n"]==len(block) and t["same"]==sum(r["same"] for r in block) and
              t["units"]==sum(r["units"] for r in block),"转写示例与分母")
        for tag in ("main","second"):
            field=tag+"_edits"
            check(t[field]==sum(r[field] for r in block) and t[tag+"_exact"]==sum(not r[field] for r in block)
                and t[tag+"_above"]==sum(r[field]>r["units"] for r in block),field)
    check(not groups,"复核分组有遗漏")
