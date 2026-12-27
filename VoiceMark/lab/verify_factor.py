"""Recompute the text-factor experiment summaries without neural dependencies."""
import csv,math,random,hashlib
from collections import Counter,defaultdict
from lab.verify import ROOT,check,read,asset_path,digest,close,content_edits
from lab.trial import manifest
from vmkit.common import read_jsonl

def table(folder,name):
    with (folder/name).open(encoding="utf-8-sig",newline="") as f:return list(csv.DictReader(f))

def rendered(row):
    return {k:str(v) if v is not None else "" for k,v in row.items()}

def verify_factor(meta,rows,folder,full):
    if not meta["complete"] and not meta.get("factor"):return
    d=meta["factor"]
    cases=d["cases"]
    check(d["observations"]==584 and d["speakers"]==len(cases)==73,"F5 文字对照")
    pool={};lead=[]
    for name in ("dev-clean","dev-other"):
        selection={}
        for line in manifest(name):selection.setdefault(line["speaker"],line)
        check(len(selection)==(40 if name=="dev-clean" else 33),name)
        lead.append(next(iter(selection.values()))["id"])
        for r in selection.values():pool[r["id"]]=(name,r)
    check(list(pool)==list(cases) and lead==d["examples"],"说话人及顺序")
    text={v["id"]:v for v in read_jsonl(ROOT/"lab/clone_text.jsonl")}
    outer={r["id"]:r for r in rows if r["bucket"]=="expanded" and r["kind"]=="registered" and "upper_wave" in r}
    by=defaultdict(list);expected=[]
    for uid,group in cases.items():
        name,original=pool[uid];sentence=text[uid]
        check([r["condition"] for r in group]==[format(i,"03b") for i in range(8)],uid)
        check(all(len({r[k] for r in group})==1 for k in ("seed","processed","truth","prompt","units","target_id")),uid)
        for r in group:
            c=r["condition"]
            by[c].append(r)
            check(r["id"]==uid and r["speaker"]==original["speaker"] and r["corpus"]==name,uid)
            initial=rows[r["source_row"]-1]
            check(initial["id"]==uid and initial["bucket"]=="open" and initial["kind"]=="registered" and
                  initial["chain"]=="raw" and initial["sha256"]==r["prompt"] and initial["truth"]==r["truth"],uid)
            ref=sentence["ref_text"];target=sentence["target_text"]
            check(r["ref_text"]==(ref if c[0]=="0" else ref.capitalize())+".",uid)
            check(r["target"]==(target if c[1]=="0" else target.capitalize())+("." if c[2]=="1" else ""),uid)
            check(r["target_id"]==sentence["target_id"] and content_edits(target,r["asr"],False)==
                  (r["units"],r["hyp"],r["edits"]),uid)
            check(r["file"]=="factor/synth/audio/"+uid+"_f"+c+".wav" and len(r["sha256"])==64,uid)
            if full:check(digest(asset_path(r["file"],ROOT/"records"))==r["sha256"],uid)
            check(0<=r["score"]<=1 and -1.00001<=r["cosine"]<=1.00001 and type(r["same_speaker"]) is bool,uid)
            check(len(r["pred"])==16 and set(r["pred"])<={"0","1"} and
                  r["errors"]==sum(x!=y for x,y in zip(r["truth"],r["pred"])),uid)
            passed=r["score"]>=.01 and r["errors"]==0
            check(passed==r["recovered"] and (passed and not r["edits"] and r["same_speaker"])==r["joint"],uid)
            check(min(r[k] for k in ("duration","batches","read_seconds","speech_seconds","synth_seconds"))>0,uid)
            other=outer.get(uid)
            if meta["complete"]:check(other is not None,uid)
            if other:check(r["seed"]==other["seed"] and r["prompt"]==other["prompt"],uid)
            endpoint=None
            if other and c in ("000","111"):endpoint=other["sha256" if c=="111" else "upper_wave"]
            check(r["endpoint"]==endpoint and r["repeat_same"]==(r["sha256"]==endpoint if endpoint else None),uid)
        def sort_key(r):
            return hashlib.sha256(("vm-factor-v1:"+uid+":"+r["condition"]).encode()).hexdigest()
        expected.extend(sorted(group,key=sort_key))
    check(table(folder,"f5-factor-records.csv")==list(map(rendered,expected)),"逐句因素表")
    for name,k,n in (("conditions","groups",8),("effects","factors",3),("contrasts","pairs",12)):
        check(len(d[k])==n and table(folder,"f5-factor-"+name+".csv")==list(map(rendered,d[k])),k)
    check([v["condition"] for v in d["groups"]]==list(by),"八种因素组合")
    for info in d["groups"]:
        part=by[info["condition"]]
        check(len(part)==info["n"]==73,"单个文字条件人数")
        for key in ("units","edits","same_speaker","recovered","joint","errors"):
            check(info[key]==sum(v[key] for v in part),key)
        check(close(info["wer"],info["edits"]/info["units"]) and
              close(info["mean_seconds"],sum(v["duration"] for v in part)/73),"文字词错率或时长")
        check(info["exact_text"]==sum(r["edits"]==0 for r in part) and
              info["comparisons"]==sum(bool(r["endpoint"]) for r in part) and
              info["identical"]==sum(r["repeat_same"] is True for r in part),"文字分组计数")
    contrasts={(r["first"],r["second"]):r for r in d["pairs"]}
    for j,key in enumerate(("reference_case","target_case","target_period")):
        info=d["factors"][j]
        check(info["factor"]==key and info["pairs"]==292 and info["speakers"]==73,key)
        changes=[0]*73;weights=[0]*73
        for first,line in by.items():
            if first[j]!="0":continue
            second=first[:j]+"1"+first[j+1:]
            test=contrasts.pop((first,second))
            diff=[b["edits"]-a["edits"] for a,b in zip(line,by[second])]
            counts=[r["units"] for r in line]
            check(test["factor"]==key and test["pairs"]==73 and test["delta_edits"]==sum(diff) and
                  sum(counts)==test["words"] and close(test["delta_wer"],sum(diff)/sum(counts)),key)
            check(test["improved"]==sum(v<0 for v in diff) and test["worse"]==sum(v>0 for v in diff),key)
            for i in range(73):changes[i]+=diff[i];weights[i]+=counts[i]
        check(sum(weights)==info["words"] and sum(changes)==info["delta_edits"] and
              close(info["delta_wer"],sum(changes)/sum(weights)),key)
        check(info["people_down"]==sum(v<0 for v in changes) and info["people_up"]==sum(v>0 for v in changes),key)
        rng=random.Random(2025);deltas=[]
        for _ in range(5000):
            idx=rng.choices(range(73),k=73)
            deltas.append(sum(changes[i] for i in idx)/sum(weights[i] for i in idx))
        deltas.sort()
        check(close(deltas[124],info["low"]) and close(deltas[4874],info["high"]),key)
    check(not contrasts,"未对应的因素比较")
