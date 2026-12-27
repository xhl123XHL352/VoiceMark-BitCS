"""Model-free cross-checks for auxiliary AudioSeal measurements and paired CosyVoice outputs."""
import csv,random,statistics,math
from collections import Counter,defaultdict
from lab.verify import ROOT,read,digest,manifest,asset_path,check,close

def table(folder,name):
    with (folder/name).open(encoding="utf-8-sig",newline="") as f:return list(csv.DictReader(f))

def raw(row):return {k:("" if val is None else str(val)) for k,val in row.items()}

def audio(file,h,full):
    check(file.endswith(".wav") and len(h)==64 and set(h)<=set("0123456789abcdef"),file)
    p=asset_path(file,ROOT/"records")
    if full:check(digest(p)==h,file)

def verify_pairs(group,rows,folder,full):
    data=table(folder,"audioseal-pairs.csv")
    check(len(data)==1460,"AudioSeal 原音与写入配对")
    pool=manifest("dev-clean")+manifest("dev-other")
    codes=random.Random(2025).sample(range(65536),730)
    rates=defaultdict(list);examples={v["key"]:v for v in group["examples"]}
    for i,item in enumerate(pool):
        a,b=data[2*i:2*i+2]
        uid=item["id"]
        check(a["id"]==b["id"]==uid and a["role"]=="clean" and b["role"]=="marked",uid)
        check(a["corpus"]==b["corpus"]==("dev-clean" if i<400 else "dev-other") and
              a["speaker"]==b["speaker"]==item["speaker"] and a["samples"]==b["samples"],uid)
        check(a["source_row"]==b["source_row"] and a["truth"]=="" and b["truth"]==format(codes[i],"016b"),uid)
        ref=rows[int(a["source_row"])-1]
        check(ref["id"]==uid and ref["sha256"]==a["sha256"] and ref["file"]==a["file"] and
              ref["kind"]=="clean" and ref["chain"]=="raw" and ref["bucket"]=="open",uid)
        check(b["file"]=="audioseal/write/audio/"+uid+".wav" and float(b["write_seconds"])>0,uid)
        for v in (a,b):
            audio(v["file"],v["sha256"],full)
            check(len(v["pred"])==16 and set(v["pred"])<={"0","1"} and float(v["seconds"])>0 and
                  0<=float(v["score"])<=1 and v["key"]==v["role"]+"_"+uid,uid)
            rates[v["role"],v["pred"]].append(v)
            if v["key"] in examples:
                expected=raw(examples.pop(v["key"]))
                check(all(v[k]==value for k,value in expected.items()),uid)
    check(not examples and len(group["examples"]) in (0,4),"重复样例")
    if group["examples"]:
        c=[v for v in group["examples"] if v["role"]=="clean"]
        check(len(c)==2 and c[0]["pred"]==c[1]["pred"] and c[0]["speaker"]!=c[1]["speaker"]
              and c[0]["sha256"]!=c[1]["sha256"],"跨人候选重复")
    f=table(folder,"audioseal-candidates.csv")
    check(len(rates)==len(f) and group["counts"]==dict(Counter(v["pred"] for v in data if v["role"]=="clean")),
          "候选分布")
    for v in f:
        part=rates.pop((v["role"],v["pred"]))
        check(len(part)==int(v["n"]) and sum(float(r["score"])==0 for r in part)==int(v["zero"]) and
              len({q["speaker"] for q in part})==int(v["speakers"]) and
              len({q["sha256"] for q in part})==int(v["unique_audio"]),v["pred"])
    exact=group["groups"]
    check(table(folder,"audioseal-counts.csv")==list(map(raw,exact)) and len(exact)==6,"用户可查的 AudioSeal 计数")
    groups=set()
    for g in exact:
        k=g["role"];name=g["corpus"]
        group_key=(k,name)
        check(group_key not in groups,group_key);groups.add(group_key)
        inp=[r for r in data if r["role"]==k and name in ("dev",r["corpus"])]
        n=len(inp)
        check(n==g["n"]=={"dev-clean":400,"dev-other":330,"dev":730}[name],group_key)
        check(len({r["sha256"] for r in inp})==g["waves"] and len({r["speaker"] for r in inp})==g["speakers"],group_key)
        same=cross=across=0
        # Enumerate pairs independently of the frequency-based combination formula.
        for j,u in enumerate(inp):
            for v in inp[:j]:
                diff=u["speaker"]!=v["speaker"]
                across+=diff
                if u["pred"]==v["pred"]:same+=1;cross+=diff
        check(g["same_pairs"]==same and g["all_pairs"]==n*(n-1)//2 and g["cross_same"]==cross and
              g["cross_total"]==across,group_key)
        z=Counter(v["pred"] for v in inp)
        mode=max(z.values())
        check(g["mode_n"]==mode and g["modes"]==list(z.values()).count(mode) and g["distinct"]==len(z) and
              g["first_mode"]==min(key for key,value in z.items() if value==mode),group_key)
        check(close(g["mean_score"],sum(float(x["score"]) for x in inp)/n) and
              g["zero"]==sum(float(x["score"])==0 for x in inp),group_key)
        if k=="clean":check(g["correct"] is None and g["exact"] is None,group_key)
        else:
            errors=[(int(v["truth"],2)^int(v["pred"],2)).bit_count() for v in inp]
            check(16*n-sum(errors)==g["correct"] and errors.count(0)==g["exact"],group_key)

def verify_sensitivity(group,rows,folder,full):
    demo=read(ROOT/"samples/audioseal-input/index.json")
    source={(r["run"],r["id"]):r for r in rows if r["bucket"]=="suite" and r["method"]=="AudioSeal"
            and (r["run"]=="cosy_controls" or r["run"] in ("edits8","quality_libri32") and r["kind"]=="identity")}
    by={}
    for uid,items in group["cases"].items():
        master=source["cosy_controls",uid]
        check(len(items)==(6 if uid in demo["found"] else 4),uid)
        for v in items:
            arm=v["arm"];n=v["threads"]
            key=(uid,arm,n)
            check(arm in ("w3","w4","demo") and n in (4,5) and key not in by,key)
            by[key]=v
            check(v["source_row"]==master["row"] and v["original_pred"]==master["pred"] and
                  v["same_as_primary"]==(v["pred"]==master["pred"]) and v["primary"]==(arm=="w3" and n==4),key)
            check(all(master[k]==v[k] for k in ("id","ref_text","target","seed","truth","speaker")),key)
            check(v["prompt_matches_archive"]==(demo["sha256"][uid]==v["prompt"]),key)
            if arm=="demo":
                check(v["prompt_matches_archive"] and uid in demo["found"] and
                      digest(ROOT/"samples/audioseal-input"/(uid+".wav"))==v["prompt"],key)
            else:
                p=source[("edits8" if arm=="w3" else "quality_libri32"),uid]
                check(v["prompt"]==p["sha256"] and v["prompt_file"]==p["file"],key)
            for k in ("","prompt_"):
                check(0<=v[k+"score"]<=1 and len(v[k+"pred"])==16 and set(v[k+"pred"])<={"0","1"},key)
            audio(v["file"],v["sha256"],full);audio(v["prompt_file"],v["prompt"],full)
            check(v["seconds"]>0 and v["read_seconds"]>0,key)
            if v["primary"]:check(v["file"]==master["file"] and v["sha256"]==master["sha256"],key)
    lines=table(folder,"audioseal-cosy.csv")
    check(len(lines)==len(by)==group["rows"]==34 and len(group["cases"])==8,"CosyVoice 复验总数")
    supplied={(x["id"],x["arm"],int(x["threads"])):x for x in lines}
    check(supplied=={key:raw(v) for key,v in by.items()},"CosyVoice 逐条数据")
    check(len(group["summary"])==6 and len(group["cross"])==5,"CosyVoice 复验条件")
    for v in group["summary"]:
        part=[r for r in by.values() if r["arm"]==v["arm"] and r["threads"]==v["threads"]]
        check(v["n"]==len(part)==(1 if v["arm"]=="demo" else 8),v["arm"])
        check(sum(r["prompt_matches_archive"] for r in part)==v["matched_prompts"] and
              sum(r["prompt_pred"]==r["truth"] for r in part)==v["prompt_correct"] and
              sum(r["pred"]==r["truth"] for r in part)==v["correct"] and
              sum(r["score"]==0 for r in part)==v["zero"] and len({r["pred"] for r in part})==v["guessed"] and
              sum(r["same_as_primary"] for r in part)==v["agree"],v["arm"])
    check(table(folder,"audioseal-sensitivity.csv")==list(map(raw,group["cross"])),"线程对照表")
    for v in group["cross"]:
        pairs=[(p,by[(uid,v["b"],v["u"])]) for (uid,arm,n),p in by.items() if n==v["t"] and arm==v["a"]]
        check(len(pairs)==v["n"] and v["identical_prompt"]==sum(a["prompt"]==b["prompt"] for a,b in pairs)
              and v["identical_wave"]==sum(a["sha256"]==b["sha256"] for a,b in pairs)
              and v["identical_pred"]==sum(a["pred"]==b["pred"] for a,b in pairs),"线程控制")

def verify_extras(meta,rows,folder,full):
    group=meta.get("audio_controls",{})
    if not meta["complete"] and not group:return
    if meta["complete"]:
        check(set(group["runs"]["completed"])=={"write","paired","s4","s5","replay"} and
              {"paired","cosy"}.issubset(group),"AudioSeal 对照覆盖")
    if "paired" in group:verify_pairs(group["paired"],rows,folder,full)
    if "cosy" in group:verify_sensitivity(group["cosy"],rows,folder,full)
