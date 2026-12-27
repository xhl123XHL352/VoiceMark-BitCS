"""Cross-check the added long-prompt controls against the unchanged main experiment."""
import csv, math, re
from collections import defaultdict
from lab.verify import ROOT, check, read, digest, close, content_edits
from lab.reference_report import (TABLES,DETAIL,COUNTS,OVERVIEW,INTERVALS,STAGES,PLAN,stats,build_records)
from vmkit.common import read_jsonl

def independent_boundary(ref,hyp,cropped):
    # Transpose the dynamic program. Last row = all prefix distances.
    norm=lambda s:re.findall(r"[0-9A-Z]+",s.replace("'","").replace("’","").upper())
    a,b=norm(ref),norm(hyp)
    score=list(range(len(a)+1))
    for i,c in enumerate(b,1):
        nxt=[i]
        for j,w in enumerate(a,1):
            nxt.append(min(score[j]+1,nxt[-1]+1,score[j-1]+(w!=c)))
        score=nxt
    n=len(a)
    k=n
    if b and cropped:
        k=n-score[:0:-1].index(min(score[1:]))
    gap=list(re.finditer(r"[A-Za-z0-9]+(?:['’]+[A-Za-z0-9]+)*",ref))
    check(len(gap)==n,"参考词边界")
    text=ref if k==n else ref[:gap[k-1].end()]+"."
    return text,n,k,len(b),score[-1],score[k]

def confirm_table(file,rows):
    with file.open(encoding="utf-8-sig",newline="") as f:
        contents=list(csv.DictReader(f))
    check(len(contents)==len(rows),file.name)
    for i,(a,b) in enumerate(zip(contents,rows),1):
        check(a=={k:"" if v is None else str(v) for k,v in b.items()},(file.name,i))

def verify_reference(meta,rows,folder,full):
    ref=meta.get("reference")
    if not ref:
        check(not meta["complete"],"缺少提示文字复验")
        return
    data=read_jsonl(folder/DETAIL)
    primary=[r for r in rows if r["bucket"]=="expanded" and r["family"]=="f5pair"]
    marked={r["id"] for r in primary if r["clipped_prompt"]}
    selected=[r for r in primary if r["id"] in marked]
    check(len(data)==len(selected)==2*len(marked)==ref["observations"],"裁剪复验样本")
    if meta["complete"]:check(len(marked)==406,"发布版长提示数量")
    check(ref["evidence"]["plan_sha256"]==digest(PLAN) and set(ref["evidence"]["stages"])==set(STAGES),"裁剪复验设计")
    check({v["row"] for v in data}=={r["row"] for r in selected},"裁剪复验选取范围")
    pairs=defaultdict(dict)
    for v in data:
        row=v["row"];r=rows[row-1]
        prompt=rows[r["prompt_row"]-1]
        uid=v["id"];kind=v["kind"]
        check(uid==r["id"] and kind in ("clean","marked") and kind not in pairs[uid],row)
        pairs[uid][kind]=v
        for k in ("kind","speaker","corpus","seed","target","target_id","truth","prompt_row"):
            check(v[k]==r[k],(row,k))
        matching={"base_file":"file","base_sha256":"sha256","base_duration":"duration","base_batches":"batches",
                  "base_pred":"pred","base_score":"score","base_asr":"asr","base_edits":"asr_edits",
                  "base_peak":"float_peak","base_fullscale":"fullscale_samples","base_flags":"flags",
                  "base_alt":"alt_asr","base_alt_edits":"alt_edits","base_cosine":"camp_cosine","base_speaker_hit":"camp_hit",
                  "cropped":"clipped_prompt","prepared_duration":"used_seconds","original_ref":"ref_text",
                  "prompt_sha256":"prompt","units":"asr_units"}
        check(all(v[k]==r[key] for k,key in matching.items()),(row,"原实验对应关系"))
        check(prompt["sha256"]==v["prompt_sha256"] and prompt["duration"]==v["prompt_duration"] and
              prompt["file"]==v["prompt_file"] and prompt["truth"]==v["truth"],row)
        boundary=independent_boundary(v["original_ref"],v["prompt_asr"],v["cropped"])
        check(boundary==tuple(v[k] for k in ("ref_text","original_words","kept_words","heard_words","full_cost","prefix_cost")),row)
        for branch,stage in (("prepared","align"),("aligned","synth")):
            path="reference/"+stage+"/audio/"+uid+"_"+kind+".wav"
            check(v[branch+"_file"]==path and re.fullmatch("[0-9a-f]{64}",v[branch+"_sha256"]),row)
            check(math.isfinite(v[branch+"_duration"]) and v[branch+"_duration"]>0,row)
        for tag in ("aligned_","base_"):
            for asr in ("asr","alt"):
                units,_,edits=content_edits(v["target"],v[tag+asr],False)
                check(units==v["units"] and v[tag+("edits" if asr=="asr" else "alt_edits")]==edits,row)
            peak=v[tag+"peak"];saturated=v[tag+"fullscale"];duration=v[tag+"duration"]
            check(math.isfinite(peak) and peak>=0 and 0<=saturated<=round(24000*duration)
                  and (peak>=1)==(saturated>0),(row,"满幅样本"))
            check(("long" in v[tag+"flags"])==(duration>30) and v[tag+"batches"]>=1,(row,"录音时长"))
            pred=v[tag+"pred"];s=v[tag+"score"]
            check(re.fullmatch("[01]{16}",pred) and 0<=s<=1 and v[tag+"above"]==(s>=.01),row)
            check(-1.00001<=v[tag+"cosine"]<=1.00001 and isinstance(v[tag+"speaker_hit"],bool),row)
            nums=[v[tag+k] for k in ("correct","exact","recovered")]
            if kind=="marked":
                ok=pred==v["truth"]
                check(nums==[16-(int(pred,2)^int(v["truth"],2)).bit_count(),ok,ok and s>=.01],row)
            else:check(v["truth"] is None and nums==[None,None,None],row)
    for uid,group in pairs.items():
        check(set(group)=={"clean","marked"},uid)
        a,b=group["clean"],group["marked"]
        check(all(a[k]==b[k] for k in ("speaker","corpus","original_ref","target","target_id","seed","units")),uid)
    summary=stats(data,rows)
    check(summary=={k:v for k,v in ref.items() if k!="evidence"},"提示裁剪配对结果、案例或区间")
    for item in ref["groups"]:
        pool=[v for v in data if (item["corpus"] in ("all",v["corpus"]) and item["kind"]==v["kind"])]
        check(item["units"]==sum(x["units"] for x in pool) and len(pool)==item["n"],item["kind"])
        for prefix in ("base_","aligned_"):
            check(item[prefix+"above"]==sum(x[prefix+"score"]>=.01 for x in pool),prefix)
            check(item[prefix+"edits"]==sum(x[prefix+"edits"] for x in pool),prefix)
            check(close(item[prefix+"cosine"],sum(x[prefix+"cosine"] for x in pool)/len(pool)),prefix)
            if item["kind"]=="marked":
                check(item[prefix+"recovered"]==sum(
                    x[prefix+"pred"]==x["truth"] and x[prefix+"score"]>=.01 for x in pool),prefix)
    for name,q in ((TABLES[1],data),(COUNTS,ref["groups"]),(OVERVIEW,ref["overview"]),(INTERVALS,ref["bands"])):
        confirm_table(folder/name,q)
    if full:
        products,evidence=build_records(ROOT/"records",rows,True)
        check(ref["evidence"]==evidence and len(data)==len(products),"参考音频和逐条记录来源")
        # Python versions differ in how sum() accumulates CAMPPlus vector products.
        # Only that recomputed scalar permits rounding. Stored CSV/JSON fields still match exactly.
        for stored,new in zip(data,products):
            check(close(stored["aligned_cosine"],new["aligned_cosine"],1e-12),(stored["row"],"复验余弦"))
            check(stored==dict(new,aligned_cosine=stored["aligned_cosine"]),(stored["row"],"复验实测记录"))
    print(f"已核对 {len(pairs)} 对长提示复验，主表与单独复验没有重复计数。",flush=True)
