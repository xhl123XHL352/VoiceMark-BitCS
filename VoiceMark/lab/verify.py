"""Validate data and frequency tables. Full mode also checks every packed resource.

The fast path uses Python's standard library and does not load PyTorch or require a GPU.
"""
import csv,datetime,hashlib,itertools,json,math,os,random,statistics,sys,tempfile,wave
from collections import Counter,defaultdict
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"core")]
from lab.trial import manifest,SETS,DIRECT,NEW
from studio.decision import LABELS,WORDS
from vmkit.common import read_jsonl
from tools.restore import checksum as digest
DATA=ROOT/"data"

def read(p):
    return json.loads(p.read_text(encoding="utf-8-sig"),parse_constant=reject_constant)
def reject_constant(s):raise ValueError("Non-finite number: "+s)
def check(condition,why):
    if not condition:raise ValueError("完整性检查未通过，"+str(why))
def close(a,b,eps=1e-10):
    if a is None or b is None:return a==b
    return math.isfinite(a) and math.isfinite(b) and abs(a-b)<eps

def asset_path(path,root=ROOT):
    q=Path(path)
    check(not q.is_absolute() and not q.drive and q.name and ".." not in q.parts,"非法文件名 "+str(q))
    return root/q

def validate_list(items,tag):
    names=set()
    for i,r in enumerate(items):
        k=r["path"]
        name=k.casefold()
        check(name not in names,"清单内出现同名文件 "+k)
        names.add(name)
        p=asset_path(k)
        check(p.is_file() and p.stat().st_size==r["bytes"] and digest(p)==r["sha256"],k)
        if (i+1)%10000==0:print(f"  {tag}  已检查 {i+1:,} 项",flush=True)
    return names

def check_locks(full):
    top=ROOT/"locks/source.jsonl"
    check(top.is_file(),"缺少源码与发布索引摘要")
    seen=validate_list(read_jsonl(top),"source")
    print(f"源码、样例与数据索引已核对，共 {len(seen):,} 项。",flush=True)
    packs=read(ROOT/"locks/packs.json")
    for group in packs:
        name=group["group"]
        lock=asset_path("locks/"+name+".jsonl")
        check(digest(lock)==group["manifest_sha256"],name)
        listing=read_jsonl(lock)
        check(len(listing)==group["files"] and sum(r["bytes"] for r in listing)==group["extracted_bytes"],name)
        if full or name=="02-core" and any(asset_path(r["path"]).exists() for r in listing):
            files=validate_list(listing,name)
            check(not files.intersection(seen),"资源包路径重叠 "+name)
            seen.update(files)
            print(f"已核验 {name}，共 {len(files):,} 项。",flush=True)
    return len(seen)

def generated_candidates(uid,truth):
    """Separate implementation. Index among all codes except truth without a 65536-item array."""
    n=len(truth)
    check(n in (10,16),uid)
    key=uid+(":tm" if n==10 else ":bank")
    seed=int(hashlib.sha256(("2025:"+key).encode()).hexdigest()[:8],16)
    x=int(truth,2)
    indices=random.Random(seed).sample(range((1<<n)-1),99)
    return [x]+[i+(i>=x) for i in indices]

def candidate_loss(uid,truth,pred):
    bank=generated_candidates(uid,truth)
    obs=int(pred,2)
    distances=[(b^obs).bit_count() for b in bank]
    best=min(distances)
    return 1-1/distances.count(best) if distances[0]==best else 1.

def independent_match(x,s):
    # L1 on the four ordinary hexadecimal digits; group lookup indices are NOT used here.
    digits=lambda b:[int(b[j:j+4],2) for j in (0,4,8,12)]
    nums=digits(x)
    val=[sum(abs(a-b) for a,b in zip(nums,digits(q))) for q in WORDS]
    ham=[sum(a!=b for a,b in zip(q,x)) for q in WORDS]
    v=min(val);h=min(ham)
    k=val.count(v);l=ham.count(h)
    a=WORDS[val.index(v)];b=WORDS[ham.index(h)]
    case={"demo":a if v<=9 else None, "no_ties":a if v<=9 and k==1 else None,
          "score50":a if v<=9 and s>=.5 else None, "group3":a if v<4 else None,
          "nearest":b if l==1 else None, "bit0":b if not h else None,
          "bit1":b if l==1 and h<2 else None, "bit2":b if l==1 and h<3 else None}
    return (case if s>=.01 else dict.fromkeys(case)),(v,k,h,l)

def check_manifests():
    result={}
    seen={}
    speakers=set()
    for name in SETS:
        rows=manifest(name)
        if name=="mandarin":
            check(len({r["sentence_id"] for r in rows})==len(rows) and all(r["speaker"] is None for r in rows),name)
        else:
            ids=Counter(r["speaker"] for r in rows)
            check(not set(ids).intersection(speakers),"独立评测清单之间有说话人重复 "+name)
            speakers.update(ids)
            if name in NEW:check(set(ids.values())=={10},name)
            if name=="open":check(set(ids.values())=={20},name)
        for i,r in enumerate(rows):
            uid=r["id"]
            if name in NEW:
                check(r["registered"]==WORDS[i%10] and 3<=r["duration"]<=10,uid)
                rand=random.Random(int(hashlib.sha256(("VM-v2-unknown:"+uid).encode()).hexdigest(),16))
                while True:
                    v=format(rand.randrange(65536),"016b")
                    if v not in WORDS:break
                check(v==r["unknown"],"未登记抽样 "+uid)
            check(uid not in result and r["input_sha256"] not in seen,"重复输入 "+uid)
            result[uid]=(name,r);seen[r["input_sha256"]]=uid
    check(len(result)==6170,"录音清单条数")
    fixture=read(ROOT/"tests/fixtures/origin.json")
    check(fixture["sha256"]==digest(ROOT/"tests/fixtures/fresh.flac") and fixture["sha256"] not in seen,
          "验收录音摘要或留出条件")
    zh=read(ROOT/"tests/fixtures/origin-zh.json")
    check(zh["sha256"]==digest(ROOT/"tests/fixtures/fresh-zh.wav") and zh["sha256"] not in seen and
          zh["sentence_id"] not in {r["sentence_id"] for name,r in result.values() if name=="mandarin"} and
          zh["speaker"] is None and ("zh-"+Path(zh["member"]).stem) not in result,
          "中文验收录音摘要或文本编号")
    uid=Path(fixture["member"]).stem
    owner=uid.split("-")[0]
    check(uid not in result and sum(name=="dev-clean" and r["speaker"]==owner
                                   for name,r in result.values())==10,"验收录音按文件留出，同人另有十句")
    return result

def check_basic(rows,meta,full):
    # Rows represent conditions, not distinct voices. Only runs with payload labels can have errors.
    check(len(rows)==meta["rows"],"展示行数")
    keys=set();buckets=Counter();per_run=Counter()
    for i,r in enumerate(rows,1):
        uid=r["id"]
        check(i==r["row"] and r["bucket"] in ("direct","open","suite","mechanism","expanded","registry"),"行号或实验组 "+str(i))
        buckets[r["bucket"]]+=1
        key=(r["bucket"],r["run"],r["id"],r["kind"],r["method"],r["chain"])
        check(key not in keys,key);keys.add(key)
        truth,pred=r["truth"],r["pred"]
        for word in (truth,pred):
            if word is not None:
                check(len(word)==(10 if r["method"]=="Timbre" else 16) and not set(word)-{"0","1"},key)
        status="decoded" if pred is not None else "signal_only" if truth is None else "no_payload"
        check(status==r["status"],key)
        check(status!="no_payload" or r["method"]=="WavMark",key)
        check(status!="signal_only" or r["method"]=="Original",key)
        err=(int(truth,2)^int(pred,2)).bit_count() if pred and truth else None
        check(r["errors"]==err,key)
        if r["score"] is not None:check(0<=r["score"]<=1,key)
        if r["far"] is not None:
            check(pred and truth and close(r["far"],candidate_loss(uid,truth,pred)),("候选库",key))
        if err is None:check(r["far"] is None,key)
        if err is not None and r["bucket"] in ("direct","suite"):check(r["far"] is not None,key)
        check(len(r["sha256"])==64 and not set(r["sha256"])-set("0123456789abcdef"),key)
        file=asset_path(r["file"],ROOT/"records")
        check(file.suffix==".wav",key)
        if full:
            with wave.open(str(file),"rb") as wf:
                check(wf.getnframes()>0 and wf.getnchannels()==1 and wf.getframerate() in (16000,22050,24000),r["file"])
        if r["bucket"]=="suite":per_run[r["run"]]+=1
    check(dict(buckets)==meta["groups"],"各组条数")
    if meta["complete"]:
        check(buckets==dict(direct=9200,open=7500,suite=744,mechanism=396,expanded=11990,registry=6000),"总条数")
        check(per_run=={"libri32":96,"vctk12":36,"edits8":328,"quality_libri32":96,"quality_vctk12":36,
          "f5_8":16,"mask8":16,"cosy8":16,"f5_controls":24,"mask_controls":24,"cosy_controls":24,
          "sentences/cosy8":16,"sentences/f5_8":16},"模型对照分组")
    return dict(buckets)

def check_frequency(values,s):
    pos=[x for x in values if x["truth"]]
    decoded=[x for x in pos if x["pred"]]
    eq=sum(x["pred"]==x["truth"] for x in pos)
    seq="".join(x["truth"] for x in decoded)
    out="".join(x["pred"] for x in decoded)
    bits=len(seq)
    right=sum(x==y for x,y in zip(seq,out))
    far=[r["far"] for r in values if r["far"] is not None]
    scores=[x["score"] for x in values if x["score"] is not None]
    for k,v in dict(positives=len(pos),decodable=len(decoded),missing=len(pos)-len(decoded),n=len(values),
                    exact=eq,total=bits,correct=right,scores=len(scores),over=sum(x>=.01 for x in scores),far_n=len(far)).items():
        check(s[k]==v,("小计",k,v,s[k]))
    check(close(s["rate"],right/bits if bits else None) and close(s["whole"],eq/len(pos) if pos else None),"准确率")
    check(close(s["far"],sum(far)/len(far) if far else None),"期望错归率")

def check_counts(rows,meta,sources):
    regular=[r for r in rows if r["bucket"] in ("open","direct")]
    seen=Counter()
    for v in regular:
        uid=v["id"];name,r=sources[uid]
        check(name==v["corpus"] and r["input_sha256"]==v["source_sha256"] and r["speaker"]==v["speaker"],uid)
        key=v["kind"]
        check((v["chain"]=="raw") or v["chain"]=="opus" and name in NEW,uid)
        check(key in (("marked","clean") if name in DIRECT else ("clean","unknown","registered")),uid)
        truth=None if key=="clean" else r["watermark"] if name in DIRECT else r[key]
        check(v["truth"]==truth and v["pred"] and v["score"] is not None,uid)
        seen[uid]+=1
    for uid,(name,r) in sources.items():
        n=2 if name in DIRECT else 6 if name in NEW else 3
        if meta["complete"] or name in meta["experiments"]:check(seen[uid]==n,(uid,n,seen[uid]))
    for series,s in meta["direct"].items():
        vals=[r for r in regular if r["bucket"]=="direct" and (series=="all" or series==r["corpus"])]
        pos=[v for v in vals if v["kind"]=="marked"]
        check_frequency(pos,s)
        check(sum(v["kind"]=="clean" and v["score"]>=.01 for v in vals)==s["clean_over"],"原音过线数")
    keys=("clean_false","unknown_false","known_hit","known_wrong","known_reject")
    methods=("demo","score50","no_ties","group3","nearest","bit0","bit1","bit2")
    tested=regular+[r for r in rows if r["family"]=="f5trio"]
    actions={}
    for v in tested:
        if v["bucket"]!="open" and v["family"]!="f5trio":continue
        uid=v["id"]
        result,values=independent_match(v["pred"],v["score"])
        check((v["group_distance"],v["group_ties"],v["bit_distance"],v["bit_ties"])==values,uid)
        check(v["old"]==result["demo"] and v["new"]==result["bit2"],uid)
        acts={}
        for k,pick in result.items():
            verdict="reject" if pick is None else "hit" if pick==v["truth"] else "wrong"
            if k=="demo":check(v["previous"]==verdict,uid)
            if k=="bit2":check(v["result"]==verdict,uid)
            kind=v["kind"]
            acts[k]=("known_"+verdict) if kind=="registered" else kind+"_false" if pick else None
        actions[v["row"]]=acts
    for name,blocks in meta["open"].items():
        cohorts=["dev-clean","dev-other"] if name=="dev" else [name]
        for chain,b in blocks.items():
            part=[r for r in tested if r["corpus"] in cohorts and r["chain"]==chain]
            n=b["n"]
            check(len(part)==3*n and len({r["id"] for r in part})==n,(name,chain))
            for m in methods:
                freq=Counter(actions[r["row"]][m] for r in part)
                check({k:freq[k] for k in keys}==b["counts"][m],("归属五项",name,chain,m))
            for k,ci in b["ci"].items():
                if ci is None:
                    check(name=="mandarin",name)
                    continue
                delta=[int(actions[v["row"]]["bit2"]==k)-int(actions[v["row"]]["demo"]==k) for v in part]
                check(ci["replicates"]==5000 and ci["yes_to_no"]==delta.count(-1)
                      and ci["no_to_yes"]==delta.count(1) and close(ci["delta"],sum(delta)/n) and
                      -1<=ci["p025"]<=ci["p975"]<=1,(name,chain,k))
            for v in b["examples"].values():
                check(v==rows[v["row"]-1] and v["corpus"] in cohorts and v["chain"]==chain,v["id"])
    check(meta["labels"]==LABELS and len(set(WORDS))==10 and all(len(w)==16 for w in WORDS),"十标签")
    domain=meta["domain"]
    space=sum(math.comb(16,n) for n in range(3))*len(WORDS)
    check(min((int(a,2)^int(b,2)).bit_count() for a,b in itertools.combinations(WORDS,2))==domain["minimum"]==5
          and domain["radius"]==2 and domain["acceptance"]["bit2"]==space,"半径与接收域")

def check_suite(rows,meta,folder):
    suite=[r for r in rows if r["bucket"]=="suite"]
    s=meta["suite"]
    check(len(suite)==s["rows"] and s["no_payload"]==sum(r["status"]=="no_payload" for r in suite),"对照行数")
    check_frequency([r for r in suite if r["kind"]=="wm_identity"],s["source"])
    for entry in s["edits"]:
        part=[r for r in suite if r["family"]=="edit" and r["method"]==entry["method"] and r["kind"]==entry["effect"]]
        check_frequency(part,entry)
    for q in s["quality"]:
        part=[r for r in suite if r.get("pesq") is not None and
              (q["method"]==r["method"] or q["method"]=="EnCodec" and r["method"]=="Original" and r["kind"]=="encodec")]
        check(len(part)==q["n"]==44,q["method"])
        for metric,field in [("pesq","pesq"),("stoi","stoi"),("si","si_snr_db")]:
            check(close(q[metric],statistics.mean(x[field] for x in part)),(q["method"],metric))
    for c in s["clones"]:
        part=[r for r in suite if r["family"]=="clone" and r["method"]==c["method"]
              and r["engine"]==c["engine"] and r["kind"]==c["style"]]
        check(len(part)==8,"克隆组声源数 "+c["engine"])
        check_frequency(part,c)
        if "wer" in c:
            check(close(c["wer"],sum(r["edits"] for r in part)/sum(r["words"] for r in part)),"语音识别词错率")
            check(c["top1"]==sum(r["top1"] for r in part),"音色最近邻")
    if "mechanism" in meta:
        for k,m in meta["mechanism"]["conditions"].items():
            part=[r for r in rows if r["bucket"]=="mechanism" and r["kind"]==k]
            check(len(part)==44,k)
            check_frequency(part,m)
    cases=read(folder/"cases.json")
    for case in cases:
        by=[case["clean"],case["marked"]]
        for engine,styles in case["models"].items():
            for label,pool in styles.items():
                by.extend(pool.values())
                if "VoiceMark" in pool and "Original" in pool:
                    marked=pool["VoiceMark"]
                    clean=pool["Original"]
                    check(marked["truth"]==case["truth"] and clean["truth"] is None,"克隆水印标记")
                    check(all(marked[k]==clean[k] for k in ("id","seed","ref_text","target","kind")),"克隆配对")
                    check(marked["prompt"]==case["marked"]["sha256"] and clean["prompt"]==case["clean"]["sha256"],"克隆提示音")
        for engine,formats in case["models"].items():
            if "sentence" not in formats:continue
            for method in ("VoiceMark","Original"):
                raw=formats["original"][method]
                alt=formats["sentence"][method]
                check(all(raw[k]==alt[k] for k in ("id","speaker","prompt","seed","truth","engine","method")),"逐句格式配对")
                check(expected_text("libri",raw["ref_text"])==alt["ref_text"] and
                      expected_text("libri",raw["target"])==alt["target"],raw["id"])
        for r in by:check(r==rows[r["row"]-1] and r["id"]==case["id"],case["id"])
    if meta["complete"]:
        check(len(cases)==8 and s["only_wave"]==52 and s["objective_count"]==176 and s["asr_count"]==80,"对照实验覆盖")
        check(s["clone_count"]==152 and {e["engine"] for e in s["clones"]}=={"F5-TTS","CosyVoice","MaskGCT"},"克隆器覆盖")
    for uid,sub in [("4507-16021-0051","libri32"),("1995-1836-0000","sentences/cosy8")]:
        found=[r for r in suite if r["run"]==sub and r["id"]==uid and r["method"]=="VoiceMark"]
        if not found and not meta["complete"]:continue
        check(len(found)==1,"案例定位 "+uid)
        v=found[0]
        loc=[pos for pos,(a,b) in enumerate(zip(v["truth"],v["pred"]),1) if a!=b]
        print("案例",uid,"写入",v["truth"],"读出",v["pred"],"差异位置",loc,flush=True)

def expected_text(name,text):
    if name not in ("libri","dev-clean","dev-other"):return text
    s=text.strip()
    check(s.isupper(),"LibriSpeech 参考文本")
    return s[0].upper()+s[1:].lower()+("" if s[-1] in ".?!" else ".")

def check_scale(rows,meta,sources):
    extra=[r for r in rows if r["bucket"]=="expanded"]
    if not extra:
        check(not meta["complete"],"缺少扩展克隆")
        return
    block=meta["scale"]
    check(len(extra)==block["count"],"扩展总数")
    people=defaultdict(list)
    labels={r["id"]:r for r in read_jsonl(ROOT/"lab/clone_text.jsonl")}
    check(len(labels)==930,"新句清单")
    by_type=Counter()
    for v in extra:
        uid=v["id"]
        c,item=sources[uid]
        source=rows[v["prompt_row"]-1]
        t=item if c in DIRECT else labels[uid]
        check(v["chain"]=="f5" and v["engine"]=="F5-TTS" and
              v["family"]==("f5pair" if c in DIRECT else "f5trio") and v["corpus"]==c,uid)
        by_type[v["family"]]+=1
        check(v["prompt"]==source["sha256"] and source["chain"]=="raw" and
              v["prompt_pred"]==source["pred"] and v["prompt_score"]==source["score"],uid)
        check(all(v[k]==source[k] for k in ("id","speaker","corpus","kind","truth","source_sha256")),uid)
        check(v["ref_text"]==expected_text(c,t["ref_text"]) and v["target"]==expected_text(c,t["target_text"])
            and v["target_id"]==t["target_id"] and v["ref_text"]!=v["target"],uid)
        seed=int(hashlib.sha256(("2025:"+uid+":tts").encode()).hexdigest()[:8],16)
        check(seed==v["seed"] and v["batches"]>=1 and v["used_seconds"]>0 and v["duration"]>0 and
              v["pred"] is not None and v["score"] is not None and v["read_seconds"]>0,uid)
        if c in DIRECT:
            check((v["kind"]=="marked")==(v["far"] is not None),uid)
        else:
            check(v["far"] is None and expected_text(c,labels[v["target_id"]]["ref_text"])==v["target"],uid)
            if v["speaker"] is not None:
                check(sources[v["target_id"]][1]["speaker"]!=v["speaker"],uid)
        people[uid].append(v)
    check(by_type==Counter(f5pair=block["pairs"],f5trio=block["triples"]),"扩展分母")
    for uid,items in people.items():
        conditions={"marked","clean"} if items[0]["family"]=="f5pair" else {"registered","unknown","clean"}
        check(len(conditions)==len(items) and conditions=={r["kind"] for r in items},uid)
        check(len({(v["ref_text"],v["target"],v["seed"]) for v in items})==1,uid)
    for name,info in block["groups"].items():
        cand=[v for v in extra if v["corpus"]==name]
        check(len(cand)==info["files"]==len(manifest(name))*(2 if name in DIRECT else 3),name)
        check(sum(v["clipped_prompt"] for v in cand)==info["clipped_prompts"],name)
        check(close(sum(v["duration"] for v in cand)/3600,info["hours"]),name)
    levels=block["level_check"]
    high={r["id"] for r in extra if r["float_peak"]>=1}
    check(set(block["groups"])=={g["corpus"] for g in levels["groups"]},"缺少峰值对照")
    for r in extra:
        check(0<=r["fullscale_samples"]<=r["generated_samples"]==round(r["duration"]*24000)
              and (r["float_peak"]>=1)==bool(r["fullscale_samples"]) and r["float_peak"]>=0,r["id"])
    for g in levels["groups"]:
        selection=[r for r in extra if r["corpus"]==g["corpus"]]
        subset={r["id"] for r in selection}
        check(len(selection)==g["outputs"] and len(subset)==g["prompts"] and len(subset&high)==g["sets_any"] and
              sum(r["float_peak"]>=1 for r in selection)==g["flagged"] and
              sum(r["fullscale_samples"] for r in selection)==g["fullscale_samples"] and
              sum(r["generated_samples"] for r in selection)==g["samples"] and
              max(r["float_peak"] for r in selection)==g["max_float_peak"],g["corpus"])
        greatest=max(selection,key=lambda r:r["fullscale_samples"]/r["generated_samples"])
        check(greatest["row"]==g["worst_row"] and close(greatest["fullscale_samples"]/greatest["generated_samples"],
             g["largest_fraction"]),"满幅采样点比例")
    seen=0
    for test in levels["strata"]:
        use=[r for r in extra if r["kind"]==test["kind"] and r["corpus"]==test["corpus"]
             and (r["id"] in high)==(test["group"]=="any")]
        check(len(use)==test["n"] and sum(r["score"]>=.01 for r in use)==test["above"],"分层过线")
        if test["kind"]!="clean":
            check(sum(r["errors"]==0 for r in use)==test["exact"] and test["bit_total"]==16*len(use)
                and sum(r["errors"] for r in use)==test["bit_total"]-test["bit_correct"],"分层位错")
        seen+=len(use)
    check(seen==len(extra),"峰值分层覆盖")
    for name,info in block["direct"].items():
        vals=[v for v in extra if v["family"]=="f5pair" and (v["corpus"]==name or name=="all")]
        pos=[v for v in vals if v["kind"]=="marked"]
        check_frequency(pos,info)
        lost=sum(v["prompt_pred"]==v["truth"] and v["errors"]!=0 for v in pos)
        gained=sum(v["prompt_pred"]!=v["truth"] and v["errors"]==0 for v in pos)
        check(lost==info["lost"] and gained==info["gained"] and
              info["prompt_exact"]+gained-lost==info["exact"] and close((gained-lost)/len(pos),info["delta"]),name)
        check(info["prompt_exact"]==meta["direct"][name]["exact"],name)
        check(info["clean_over"]==sum(v["score"]>=.01 for v in vals if v["kind"]=="clean"),name)
        check(info["exact_and_gate"]==sum(v["score"]>=.01 and v["errors"]==0 for v in pos),name)
    for name,groups in block["transfer"].items():
        cohort=("dev-clean","dev-other") if name=="dev" else (name,)
        for k,stats in groups.items():
            check_frequency([v for v in extra if v["corpus"] in cohort and v["kind"]==k],stats)
    if meta["complete"]:
        check(len(people)==5530 and block["pairs"]==9200 and block["triples"]==2790,"扩展组不完整")

def check_registry(meta,rows,sources):
    expanded=[x for x in rows if x["bucket"]=="registry"]
    if not expanded:
        check(not meta["complete"],"缺少百标签追加评测")
        return
    group=meta["registry"]
    dec=group["settings"]
    words=tuple(v["bits"] for v in group["labels"])
    check(len(set(words))==100 and words[:10]==WORDS,"固定字典")
    codes=[int(x,2) for x in words]
    check(min((a^b).bit_count() for a,b in itertools.combinations(codes,2))==dec["minimum"]==5,"最小距离")
    check(dec["strings"]==1700 and dec["radius"]==1 and group["bit2_space"]==13700 and
          1700<=65536*dec["budget"]<13700,"固定库覆盖")
    check(len(expanded)==group["records"]==6000,"额外观测")
    cases={r["id"]:r for r in read_jsonl(ROOT/"lab/registry100.jsonl")}
    check(len(cases)==1000 and Counter(x["registered"] for x in cases.values())=={k:10 for k in words},"标签均衡")
    check(all(x["unknown"] not in words and x["unknown"]!=x["registered"] for x in cases.values()),"排除登记值")
    speakers=Counter(r["speaker"] for r in cases.values())
    check(len(speakers)==100 and set(speakers.values())=={10},"固定库分层抽样")
    check(set(speakers).isdisjoint(r["speaker"] for r in rows if r["bucket"] in ("open","suite")),"说话人隔离")
    digits=lambda n:((n>>12)&15,(n>>8)&15,(n>>4)&15,n&15)
    grouped=[digits(n) for n in codes]
    outcomes=defaultdict(Counter);conditions=defaultdict(set)
    for r in expanded:
        uid=r["id"]
        c,origin=sources[uid]
        v=cases[uid];kind=r["kind"];ch=r["chain"]
        check(c=="vctk" and origin["input_sha256"]==r["source_sha256"]==v["input_sha256"] and
              r["speaker"]==origin["speaker"]==v["speaker"] and r["truth"]==v.get(kind),uid)
        check(r["chain"] in ("raw","opus") and kind in ("clean","registered","unknown"),uid)
        conditions[uid].add((kind,ch))
        p=int(r["pred"],2);d=digits(p)
        by_num=[sum(abs(i-j) for i,j in zip(d,alt)) for alt in grouped]
        by_bit=[(c^p).bit_count() for c in codes]
        short=min(by_num);dist=min(by_bit);k=by_bit.count(dist)
        check(r["group_distance"]==short and r["group_ties"]==by_num.count(short) and
              r["bit_distance"]==dist and r["bit_ties"]==k,uid)
        ok=r["score"]>=.01
        matched=words[by_bit.index(dist)] if ok and k==1 else None
        picks={"demo":words[by_num.index(short)] if ok and short<10 else None,
               "nearest":matched,"adaptive":matched if dist<=1 else None,
               **{"bit"+str(n):matched if dist<=n else None for n in range(3)}}
        check(r["choices"]==picks and r["old"]==picks["demo"] and r["new"]==picks["adaptive"],uid)
        for method,code in picks.items():
            verdict="reject" if not code else "hit" if code==r["truth"] else "wrong"
            if method in ("demo","adaptive"):
                check(verdict==r["previous" if method=="demo" else "result"],(uid,method))
            metric="known_"+verdict if kind=="registered" else kind+"_false" if code else None
            outcomes[ch,method][metric]+=1
    check(len(conditions)==1000 and all(len(v)==6 for v in conditions.values()),"固定库六路齐全")
    for ch,stats in group["groups"].items():
        check(stats["n"]==1000 and stats["speakers"]==100,"固定库分母")
        for key,v in stats["counts"].items():
            check({k:outcomes[ch,key][k] for k in v}==v,(ch,key))
        for base,metrics in stats["ci"].items():
            for key,m in metrics.items():
                delta=outcomes[ch,"adaptive"][key]-outcomes[ch,base][key]
                check(m["replicates"]==5000 and close(m["delta"],delta/1000) and m["no_to_yes"]-m["yes_to_no"]==delta,key)
        for r in stats["examples"].values():check(r==rows[r["row"]-1] and r["bucket"]=="registry",r["id"])

def check_capacity(meta,rows,folder):
    def read_table(name):
        with (folder/name).open(encoding="utf-8-sig",newline="") as f:return list(csv.DictReader(f))
    cap=meta["equal_size"]
    codes=read_table("matched-words.csv")
    check(cap["capacity"]==137 and cap["total"]==len(codes)==1370,"固定接收数量")
    first={v["word"]:v["label"] for v in codes}
    check(Counter(first.values())=={k:137 for k in WORDS},"各标签接收数")
    for v in codes:
        choice,attr=independent_match(v["word"],1.)
        check(choice["no_ties"]==v["label"] and attr[0]==int(v["distance"])<=int(v["cutoff"]),v["word"])
    features={}
    for x in rows:
        if x["bucket"]!="open" and x["family"]!="f5trio":continue
        word=x["pred"]
        if word not in features:features[word]=independent_match(word,1.)[0]
    columns=("clean_false","unknown_false","known_hit","known_wrong","known_reject")
    trials=defaultdict(list)
    for v in read_table("matched-sensitivity.csv"):trials[v["corpus"],v["chain"]].append(v)
    def outcomes(items,rule,threshold):
        totals=Counter()
        for x in items:
            word=x["pred"]
            pred=first.get(word) if rule=="fixed" else features[word][rule]
            if x["score"]<threshold:pred=None
            if x["kind"]=="registered":
                totals["known_reject" if pred is None else "known_hit" if pred==x["truth"] else "known_wrong"]+=1
            elif pred:totals[x["kind"]+"_false"]+=1
        return {k:totals[k] for k in columns}
    for corpus,all_groups in meta["open"].items():
        keys=("dev-clean","dev-other") if corpus=="dev" else (corpus,)
        for chain,b in all_groups.items():
            items=[x for x in rows if x["corpus"] in keys and x["chain"]==chain and (x["bucket"]=="open" or x["family"]=="f5trio")]
            check(len(items)==b["n"]*3,corpus)
            runs=trials.pop((corpus,chain))
            check([int(t["seed"]) for t in runs]==list(range(2025,2125)),"补充实验种子")
            fixed=outcomes(items,"fixed",.01)
            check(b["equal_size"]["first"]==fixed=={k:int(runs[0][k]) for k in columns},corpus)
            for k in columns:
                vals=[int(r[k]) for r in runs]
                check(b["equal_size"]["low"][k]==min(vals) and b["equal_size"]["high"][k]==max(vals),k)
            gates=[v["t"] for v in b["thresholds"]]
            check(len(gates)==20 and sorted(set(gates))==gates and .01 in gates and gates[0]==0. and gates[-1]==1.,"门槛覆盖")
            for test in b["thresholds"]:
                for rule in ("demo","bit2"):
                    check(test[rule]==outcomes(items,rule,test["t"]),("门槛计数",corpus,chain,rule))
    check(not trials,"未登记的额外对照")

def check_samples(rows,meta,folder):
    if not meta["complete"] or folder.resolve()!=DATA.resolve():return
    from tools.showcase import select
    expected=select(folder)
    sample=ROOT/"samples/showcase"
    entries=read(sample/"index.json")
    check(expected==[{k:v for k,v in r.items() if k!="bytes"} for r in entries],"精选音频清单")
    keys=set()
    alternatives={v[k]:v[ref] for group in meta["thread_checks"]["cases"].values() for v in group
                       for k,ref in [("sha256","file"),("prompt","prompt_file")]}
    others={r["upper_wave"]:r["upper_file"] for r in rows if "upper_wave" in r}
    for group in meta.get("factor",{}).get("cases",{}).values():
        for row in group:others[row["sha256"]]=row["file"]
    if meta.get("reference"):
        for ref in read_jsonl(folder/"f5-reference-records.jsonl"):
            for k in ("aligned","prepared"):
                h=ref[k+"_sha256"]
                # A repeated audio digest can occur in multiple physical locations.
                others.setdefault(h,ref[k+"_file"])
    controls=meta.get("audio_controls",{})
    for item in controls.get("paired",{}).get("examples",[]):
        others[item["sha256"]]=item["file"]
    for group in controls.get("cosy",{}).get("cases",{}).values():
        for r in group:
            others[r["sha256"]]=r["file"]
            others[r["prompt"]]=r["prompt_file"]
    for v in entries:
        h=v["sha256"];f=asset_path(h+".wav",sample)
        check(h not in keys and f.stat().st_size==v["bytes"] and digest(f)==h,h)
        if v["row"] is None:check(alternatives.get(h,others.get(h))==v["file"],h)
        else:
            r=rows[v["row"]-1]
            check(r["sha256"]==h and r["file"]==v["file"],h)
        keys.add(h)
    check(keys=={f.stem for f in sample.glob("*.wav")},"精选目录存在未登记文件")
    check(keys.issuperset(alternatives),"MaskGCT 复验音频未随源码打包")

def check_threads(meta,rows):
    if "thread_checks" not in meta:
        check(not meta["complete"],"缺少 MaskGCT 线程复验")
        return
    report=meta["thread_checks"]
    groups=report["cases"]
    primary={r["id"]:r for r in rows if r["bucket"]=="suite" and r["run"]=="mask8" and r["method"]=="VoiceMark"}
    check(set(primary)==set(groups) and len(groups)==8,"线程复验配对数")
    arms=["w4_s4","w5_s4","w5_s6","w4_s6","wdemo_s4"]
    expected={(tag,n) for tag in arms for n in (4,5)}
    check(len(report["settings"])==10 and {(r["experiment"],r["reader"]) for r in report["settings"]}==expected,"复验配置")
    for uid,cases in groups.items():
        p=primary[uid]
        check([r["experiment"] for r in cases]==arms,uid)
        check(cases[0]["sha256"]==p["sha256"] and cases[0]["prompt"]==p["prompt"] and cases[0]["pred4"]==p["pred"],uid)
        for v in cases:
            check(v["id"]==uid and v["truth"]==p["truth"] and v["seed"]==p["seed"],uid)
            check(v["same_read"]==(v["pred4"]==v["pred5"]) and v["same_gate"]==((v["score4"]>=.01)==(v["score5"]>=.01)),uid)
            check(v["same_wave_as_main"]==(v["sha256"]==p["sha256"]) and v["same_prompt_as_main"]==(v["prompt"]==p["prompt"]),uid)
    for s in report["settings"]:
        values=[group[arms.index(s["experiment"])] for group in groups.values()]
        key="pred"+str(s["reader"])
        check(sum(row[key]==row["truth"] for row in values)==s["exact"],"复验整串")
        check(sum((int(row[key],2)^int(row["truth"],2)).bit_count() for row in values)==128-s["correct"],"复验位错")
        check(sum(row["score"+str(s["reader"])]>=.01 for row in values)==s["positive_over"],"复验过线")
    check(report["files"]==80 and report["observations"]==160 and report["added_syntheses"]==64,"追加量")

def content_edits(x,y,zh):
    import re,unicodedata
    if zh:
        chars=lambda s:[t for t in unicodedata.normalize("NFKC",s).upper() if t.isalnum()]
    else:chars=lambda s:re.findall(r"[0-9A-Z]+",s.replace("'","").replace("’","").upper())
    a=chars(x);b=chars(y)
    if a==b:return (len(a),len(b),0)
    # Independent dynamic program with hypothesis as the outer dimension.
    tmp=list(range(len(a)+1))
    for word in b:
        lead=tmp[0]
        tmp[0]+=1
        for j,token in enumerate(a,1):
            old=tmp[j]
            tmp[j]=min(tmp[j]+1,tmp[j-1]+1,lead+(token!=word))
            lead=old
    return len(a),len(b),tmp[-1]

def check_content(meta,rows,sources):
    if "content" not in meta:
        check(not meta["complete"],"缺少语音复核")
        return
    from lab.content_report import mapping
    info=meta["content"]
    grouped=defaultdict(list)
    labels={x["id"]:x for x in read_jsonl(ROOT/"lab/clone_text.jsonl")}
    fold=mapping()
    used=0
    for r in rows:
        if "asr_metric" not in r:continue
        c=r["corpus"];uid=r["id"]
        zh=c=="mandarin"
        if r["bucket"]=="expanded":
            cond=r["kind"]
            check(r["asr_ref"]==r["target"] and -1.00001<=r["camp_cosine"]<=1.00001,uid)
        else:
            cond="source"
            check(r["kind"]=="clean" and r["chain"]=="raw" and r["camp_cosine"] is None,uid)
            check(r["asr_ref"]==(sources[uid][1] if c in DIRECT else labels[uid])["ref_text"],uid)
        check(r["asr_metric"]==("CER" if zh else "WER"),uid)
        check(content_edits(r["asr_ref"],r["asr"],zh)==(r["asr_units"],r["asr_hyp"],r["asr_edits"]),uid)
        if zh:
            check(r["camp_size"] is None and r["camp_hit"] is None and r["camp_nearest"] is None,uid)
            check(r["asr_folded"]==content_edits(r["asr_ref"].translate(fold),r["asr"].translate(fold),True)[2],uid)
        else:
            check(r["asr_folded"] is None and r["camp_hit"]==(r["camp_target"]>r["camp_other"])==(r["speaker"]==r["camp_nearest"]),uid)
        grouped[c,cond].append(r)
        used+=1
    check(used==info["count"] and len(grouped)==len(info["groups"]),"转写覆盖")
    for group in info["groups"]:
        key=(group["corpus"],group["kind"])
        v=grouped.pop(key)
        check(len(v)==group["n"]==len(manifest(key[0]))==len({r["id"] for r in v}),key)
        units=sum(r["asr_units"] for r in v)
        errors=sum(r["asr_edits"] for r in v)
        check(units==group["units"] and group["edits"]==errors and close(group["rate"],errors/units),key)
        check(group["empty"]==sum(r["asr_hyp"]==0 for r in v) and group["exact"]==sum(r["asr_edits"]==0 for r in v),key)
        if key[0]=="mandarin":
            check(group["top1"] is None and close(group["folded_cer"],sum(r["asr_folded"] for r in v)/units),key)
        else:
            check(group["top1"]==sum(r["camp_hit"] for r in v) and group["speakers"]==len({r["speaker"] for r in v}),key)
        if key[1]!="source":check(close(group["cosine"],statistics.mean(r["camp_cosine"] for r in v)),key)
    if meta["complete"]:check(used==17520 and len(info["groups"])==18,"语句与音色统计不完整")

def check_format_pairs(meta,rows,folder,full):
    # Re-derive all-caps WER, rule outcomes, exact payloads and joint counts
    # from published rows without loading any speech or watermark models.
    found=[r for r in rows if "upper_wave" in r]
    if not found:
        check(not meta["complete"] and "format_check" not in meta,"缺少文本对照")
        return
    data=meta["format_check"]
    check(len(found)==data["comparisons"] and data["replicates"]==5000,"文本样本量")
    names=set(data["protocols"])
    if meta["complete"]:
        check(len(found)==2190 and names=={"dev-clean","dev-other"},"缺少首轮开发集")
    with (folder/"f5-text-pairs.csv").open(encoding="utf-8-sig",newline="") as f:
        tab=list(csv.DictReader(f))
    check(len(tab)==len(found),"逐条文本对照")
    lookup={int(v["row"]):v for v in tab}
    check(len(lookup)==len(found),"重复行号")
    src={x["id"]:x for x in read_jsonl(ROOT/"lab/clone_text.jsonl")}
    groups=defaultdict(list)
    for r in found:
        ident=r["id"];name=r["corpus"];kind=r["kind"]
        check(r["bucket"]=="expanded" and name in names and kind in ("clean","registered","unknown"),ident)
        check(r["upper_ref_text"]==src[ident]["ref_text"] and
              r["upper_target"]==src[ident]["target_text"] and r["target_id"]==src[ident]["target_id"],ident)
        check(r["upper_units"]==r["asr_units"] and content_edits(r["upper_target"],r["upper_asr"],False)==
              (r["upper_units"],r["upper_hyp"],r["upper_edits"]),ident)
        check(r["upper_duration"]>0 and r["upper_batches"]>0 and -1.00001<=r["upper_cosine"]<=1.00001 and
              type(r["upper_speaker_hit"])==bool and r["upper_item_seconds"]>0 and r["upper_read_seconds"]>0,ident)
        check(r["upper_file"]==f"uppercase/scale/{name}/synth/audio/{ident}_{kind}.wav",ident)
        if full:check(digest(ROOT/"records"/r["upper_file"])==r["upper_wave"],ident)
        check(len(r["upper_wave"])==64 and not set(r["upper_wave"])-set("0123456789abcdef"),ident)
        pred,score=r["upper_pred"],r["upper_score"]
        check(len(pred)==16 and not set(pred)-set("01") and 0<=score<=1,ident)
        acts=independent_match(pred,score)[0]
        for rule,method,key in (("demo","old","previous"),("bit2","new","result")):
            x=acts[rule]
            outcome="reject" if x is None else "hit" if x==r["truth"] else "wrong"
            check(r["upper_"+method]==x and r["upper_"+key]==outcome,ident)
        fields=lookup.pop(r["row"])
        derived={"recovered","recovered_and_checked"}
        required=derived|{k for k in r if k.startswith(("upper_","alt_"))}
        check(required.issubset(fields),ident)
        for k,v in fields.items():
            if kind=="clean" and k in derived:
                # No watermark was written. These CSV cells must be empty, not a measured failure.
                check(r["truth"] is None and k not in r and v=="",(ident,k))
            elif not meta["complete"] and k.startswith(("upper_alt_","alt_")) and k not in r:
                check(v=="",(ident,k))
            else:
                check(k in r,(ident,k))
                raw="" if r[k] is None else str(r[k])
                if isinstance(r[k],str) and raw[:1] in ("=","+","-","@","\t","\r"):raw="'"+raw
                check(v==raw,(ident,k))
        groups[name,kind].append(r)
        if len(names)==2:groups["dev",kind].append(r)
    check(not lookup and len(groups)==len(data["groups"]),"文本分组")
    for g in data["groups"]:
        name,kind=g["corpus"],g["kind"]
        sample=groups.pop((name,kind))
        n=len(sample)
        check(g["n"]==n==len({r["id"] for r in sample}) and
              g["speakers"]==len({r["speaker"] for r in sample}),name)
        size=sum(r["asr_units"] for r in sample)
        check(g["units"]==size and g["edits_down"]==sum(r["upper_edits"]>r["asr_edits"] for r in sample)
              and g["edits_up"]==sum(r["upper_edits"]<r["asr_edits"] for r in sample)
              and g["pred_changed"]==sum(r["pred"]!=r["upper_pred"] for r in sample)
              and g["same_digest"]==sum(r["sha256"]==r["upper_wave"] for r in sample),name)
        for prefix,s,ed,sp,cs in (("upper_","upper_","upper_edits","upper_speaker_hit","upper_cosine"),
                                  ("sentence_","","asr_edits","camp_hit","camp_cosine")):
            proxy=[r for r in sample if r[sp] and not r[ed]]
            edits=sum(r[ed] for r in sample)
            totals=dict(edits=edits,wer=edits/size,exact_text=sum(not r[ed] for r in sample),
                speaker=sum(r[sp] for r in sample),proxy=len(proxy),cosine=statistics.mean(r[cs] for r in sample),
                gate=sum(r[s+"score"]>=.01 for r in sample))
            for before,tag in (("previous","demo_"),("result","")):
                for v in ("hit","wrong","reject"):
                    if before=="previous" and v=="reject":continue
                    totals[tag+v]=sum(r[s+before]==v for r in sample)
            if kind=="clean":totals.update(dict.fromkeys(("errors","exact_word","recovered","joint")))
            else:
                ok=[r for r in sample if r[s+"pred"]==r["truth"]]
                totals.update(errors=sum(a!=b for r in sample for a,b in zip(r[s+"pred"],r["truth"])),
                       exact_word=len(ok),recovered=sum(r[s+"score"]>=.01 for r in ok),
                       joint=sum(r[s+"pred"]==r["truth"] and r[s+"score"]>=.01 for r in proxy))
            for k,v in totals.items():check(close(v,g[prefix+k]),(name,kind,prefix,k))
        for key in ("wer","proxy")+(("recovered","joint") if kind!="clean" else ()):
            check(g[key+"_low"]<=g[key+"_high"],(name,kind,key))
    check(not groups,"遗漏分组")

def check_speech_pairs(meta,rows,folder):
    content=meta.get("content",{})
    data=[r for r in rows if r["bucket"]=="expanded" and r.get("asr_metric")]
    if not data:
        check(not meta["complete"] and "paired" not in content,"缺少新句配对")
        return
    report=content["paired"]
    raw={v["id"]:v for v in data if v["kind"]=="clean"}
    pairs={r["row"]:r for r in data if r["kind"]!="clean"}
    check(len(raw)==report["controls"] and len(pairs)==report["comparisons"],"配对数量")
    check(not meta["complete"] or (len(raw),len(pairs),len(report["groups"]))==(5530,6460,11),"配对覆盖")
    with (folder/"speech-paired-rows.csv").open(encoding="utf-8-sig",newline="") as f:
        for line in csv.DictReader(f):
            row=pairs.pop(int(line["row"]));uid=row["id"];u=raw[uid]
            check(u["sha256"]==row["control_wave"]==line["control_sha256"] and row["sha256"]==line["sha256"]
                  and u["row"]==row["control_row"]==int(line["control_row"]) and line["id"]==uid,uid)
            check(all(row[k]==u[k] for k in ("corpus","target","asr_units","ref_text","seed")),uid)
            exact=row["errors"]==0 and row["score"]>=.01
            ok=row["asr_edits"]==0 and (row["speaker"] is None or row["speaker"]==row["camp_nearest"])
            check(row["recovered"]==exact and row["speech_check"]==ok and row["recovered_and_checked"]==(exact and ok),uid)
            check((str(exact),str(ok),str(exact and ok))==(line["verified"],line["proxy"],line["joint"]),uid)
    check(not pairs,"漏掉配对结果")
    for s in report["groups"]:
        name=s["corpus"]
        cohort=DIRECT if name=="all" else ("dev-clean","dev-other") if name=="dev" else (name,)
        part=[r for r in data if r["corpus"] in cohort and r["kind"]==s["kind"]]
        controls=[raw[z["id"]] for z in part]
        status=Counter((v["recovered"],v["speech_check"]) for v in part)
        check(status[True,True]==s["joint"] and status[False,True]==s["miss_in_proxy"] and
              status[True,False]==s["hit_without_proxy"] and status[False,False]==s["neither"],name)
        check(s["n"]==len(part) and s["verified"]==s["joint"]+s["hit_without_proxy"]
            and s["proxy"]==s["joint"]+s["miss_in_proxy"],name)
        check(s["text_exact"]==sum(not r["asr_edits"] for r in part)==s["control_text_exact"]-s["text_lost"]+s["text_gained"]
            and s["control_text_exact"]==sum(not r["asr_edits"] for r in controls),name)
        check(s["control_proxy"]==sum(r["asr_edits"]==0 and r["camp_hit"] is not False for r in controls),name)
        check(s["units"]==sum(r["asr_units"] for r in controls) and s["control_edits"]==sum(r["asr_edits"] for r in controls)
            and s["edits"]==sum(r["asr_edits"] for r in part) and
            close(s["mean_cosine_delta"],statistics.fmean(r["camp_cosine"] for r in part)
                   -statistics.fmean(r["camp_cosine"] for r in controls)),name)
        check(s["speaker_hit"]==(sum(r["camp_hit"] for r in part) if name!="mandarin" else None),name)

def check_target_balance(meta,rows,folder,sources):
    clips=[r for r in rows if r["bucket"]=="expanded" and r["kind"]!="clean"]
    if not clips:
        check(not meta["complete"] and "target_balance" not in meta,"目标句缺失")
        return
    from fractions import Fraction
    parts=defaultdict(list)
    for r in clips:
        name=r["corpus"]
        if name in DIRECT:
            corpus,original=sources[r["target_id"]]
            check(corpus==name and r["target"]==expected_text(name,original["ref_text"]) and
                  original["speaker"]!=r["speaker"],"新句与原清单不符 "+r["id"])
        parts[name,r["kind"],r["target"]].append(r)
    board=meta["target_balance"]
    check(len(board)==len({(k[0],k[1]) for k in parts}) and
          (not meta["complete"] or len(board)==8),"目标句对照的条件数")
    def safe(v):
        return ("'" if v[0] in "=+-@\t\r" else "")+v
    with (folder/"f5-target-usage.csv").open(encoding="utf-8-sig",newline="") as f:
        lines=list(csv.DictReader(f))
    check(len(parts)==len(lines),"缺少目标句明细")
    by_first={int(r["rows"].split()[0]):r for r in lines}
    check(len(by_first)==len(lines),"目标句首行重复")
    for (name,kind,text),items in parts.items():
        e=by_first[items[0]["row"]]
        goals={v["target_id"] for v in items}
        n=sum(v["pred"]==v["truth"] and v["score"]>=.01 for v in items)
        check((e["corpus"],e["kind"],e["target"])==(name,kind,safe(text)) and
              (int(e["n"]),int(e["recovered"]),int(e["target_ids"]))==(len(items),n,len(goals)) and
              list(map(int,e["rows"].split()))==[v["row"] for v in items],"目标句逐行复算")
    with (folder/"f5-target-balance.csv").open(encoding="utf-8-sig",newline="") as f:
        table=list(csv.DictReader(f))
    check(len(table)==len(board),"目标句摘要")
    keys=set()
    for v,line in zip(board,table):
        key=(v["corpus"],v["kind"])
        check(key not in keys and line=={k:safe(str(a)) if k=="example" else str(a) for k,a in v.items()},"目标句摘要内容")
        keys.add(key)
        pool=[x for x in clips if (x["corpus"],x["kind"])==key]
        count=Counter(x["target"] for x in pool)
        votes=[x for x in pool if x["truth"]==x["pred"] and x["score"]>=.01]
        per_text=sum((Fraction(1,count[x["target"]]) for x in votes),Fraction())/len(count)
        per_clip=len(votes)/len(pool)
        check(len({x["id"] for x in pool})==len(pool)==v["n"] and len(votes)==v["recovered"] and
              v["target_ids"]==len({x["target_id"] for x in pool}) and len(count)==v["distinct"] and
              count.most_common(1)[0]==(v["example"],v["most"]) and
              v["repeated"]==sum(i>=2 for i in count.values()) and
              close(v["per_recording"],per_clip) and close(v["per_text"],float(per_text)) and
              close(v["difference_pp"],100*(float(per_text)-per_clip)),"按句等权复核 "+str(key))

def check_additional(meta,rows,folder):
    by_wave=defaultdict(list)
    for v in rows:by_wave[v["sha256"]].append(v)
    s=meta["consistency"]
    check(s["n"]==len(rows) and len(by_wave)==s["files"],"不同文件摘要数")
    check(sum(len(v)>1 for v in by_wave.values())==s["shared_groups"] and
          sum(len(v) for v in by_wave.values() if len(v)>1)==s["shared_rows"],"重复摘要数")
    check(Counter(v["status"] for v in rows if v["status"]!="decoded")==Counter(s["missing"]),"缺失与未返回")
    if "suite_read" not in meta:
        check(not meta["complete"],"缺少二次盲检记录")
        return
    summary=meta["suite_read"]
    with (folder/"suite-blind-check.csv").open(encoding="utf-8-sig",newline="") as f:entries=list(csv.DictReader(f))
    check(len(entries)==summary["rows"]==692,"实验对照复检")
    ids=set();changes=[]
    for item in entries:
        n=int(item["row"]);r=rows[n-1]
        check(n not in ids and r["bucket"]=="suite" and r["sha256"]==item["sha256"] and r["status"]!="signal_only",n)
        ids.add(n)
        check((r["pred"] or "")==item["initial_pred"],n)
        if item["pred"]!=item["initial_pred"]:changes.append(n)
    check(changes==summary["changed"] and summary["same"]==692-len(changes),"二次盲检差异")

def check_source_splits(meta,rows,folder,sources):
    sub=[r for r in rows if r["bucket"] in ("direct","expanded") and r["corpus"]=="libri"]
    if not sub and not meta["complete"]:return
    info=meta["libri_split"]
    check(info["manifest"]==digest(ROOT/"lab/libri.jsonl"),"提示清单版本")
    specs={v["split"]:v for v in info["design"]}
    names={uid:r["source"].split("LibriSpeech-")[1] for uid,(name,r) in sources.items() if name=="libri"}
    check(Counter(names.values())=={"test-clean":2513,"test-other":87} and set(names.values())==set(specs),
          "提示语音实际子集")
    for row in rows:
        if row["bucket"] not in ("direct","expanded") or row["corpus"]!="libri":
            check("libri_split" not in row and "sentence_split" not in row,"子集适用范围")
            continue
        uid=row["id"];m=sources[uid][1]
        check(row["libri_split"]==names[uid],uid)
        if row["bucket"]=="expanded":
            check(row["target_id"]==m["target_id"] and row["sentence_split"]==names[row["target_id"]],uid)
        else:check("sentence_split" not in row,uid)
    for key,info_row in specs.items():
        uids=[uid for uid,name in names.items() if name==key]
        people=sorted(set(sources[v][1]["speaker"] for v in uids))
        check(info_row["n"]==len(uids) and people==info_row["speakers"],key)
        check(people==["3528"] if key=="test-other" else len(people)==40,key)
        counts=Counter(names[sources[v][1]["target_id"]] for v in uids)
        check(info_row["text_other"]==counts["test-other"] and info_row["text_clean"]==counts["test-clean"],key)
    with (folder/"libri-split.csv").open(encoding="utf-8-sig",newline="") as f:
        check(list(csv.DictReader(f))==[{k:str(v) for k,v in d.items()} for d in info["summary"]],"子集汇总文件")
    coverage={(r["bucket"],r["libri_split"]) for r in sub}
    for group in info["summary"]:
        bucket,key=group["bucket"],group["split"]
        coverage.remove((bucket,key))
        q=[r for r in sub if r["bucket"]==bucket and r["libri_split"]==key]
        m=[v for v in q if v["truth"] is not None]
        c=[v for v in q if v["truth"] is None]
        check(len(c)==len(m)==group["n"]==specs[key]["n"] and group["speakers"]==len(specs[key]["speakers"]),key)
        check(group["total"]==len(m)*16 and group["correct"]==sum(x==y for r in m for x,y in zip(r["pred"],r["truth"])),key)
        check(group["exact"]==sum(r["pred"]==r["truth"] for r in m) and
              group["recovered"]==sum(r["pred"]==r["truth"] and r["score"]>=.01 for r in m),key)
        check(group["clean_over"]==sum(v["score"]>=.01 for v in c) and
              group["marked_over"]==sum(v["score"]>=.01 for v in m),key)
    check(not coverage and (not meta["complete"] or len(info["summary"])==4),"子集覆盖")

def verify_tables(folder=DATA,full=False,partial=False):
    meta=read(folder/"summary.json")
    check(partial or meta["complete"],"缺少完整标记")
    rows=read_jsonl(folder/"signals.jsonl")
    sources=check_manifests()
    batches=check_basic(rows,meta,full)
    check_counts(rows,meta,sources)
    check_source_splits(meta,rows,folder,sources)
    check_suite(rows,meta,folder)
    check_scale(rows,meta,sources)
    check_target_balance(meta,rows,folder,sources)
    from lab.verify_second import verify_second
    verify_second(meta,rows,folder,full)
    from lab.verify_reference import verify_reference
    verify_reference(meta,rows,folder,full)
    check_threads(meta,rows)
    check_content(meta,rows,sources)
    check_speech_pairs(meta,rows,folder)
    check_format_pairs(meta,rows,folder,full)
    from lab.verify_audioseal import verify_extras
    verify_extras(meta,rows,folder,full)
    from lab.verify_factor import verify_factor
    verify_factor(meta,rows,folder,full)
    check_additional(meta,rows,folder)
    check_capacity(meta,rows,folder)
    check_registry(meta,rows,sources)
    from lab.verify_support import verify_support
    verify_support(meta,rows,folder,full)
    from lab.check_size import check_size
    check_size(meta,rows,folder)
    check_samples(rows,meta,folder)
    print("逐行复算通过",batches,flush=True)
    return meta

def check_replayed_audio(rows,stats,records,cosy):
    """Verify per-condition evidence against saved inputs, runs and original table extracts."""
    prompts=read(ROOT/"samples/audioseal-input/index.json")["sha256"]
    old={v["id"]:v for v in records.values() if v["run"]=="cosy_controls" and v["method"]=="AudioSeal"}
    pending={(uid,v["arm"],v["threads"]):v for uid,group in cosy["cases"].items() for v in group}
    check(set(prompts)==set(old)==set(cosy["cases"]) and len(old)==8,"AudioSeal 输入表")
    check(len(rows)==len(pending)==cosy["rows"]==34,"AudioSeal 重放条件数")
    matched=set()
    total=dict(rows=len(rows),same_prompts=0,same_waves=0,same_candidates=0)
    for r in rows:
        uid=r["id"]
        item=pending.pop((uid,r["arm"],int(r["threads"])))
        ref=old[uid]
        check(ref["source_row"]==r["archive_row"] and ref["observation"]==r["observation"]
              and int(r["observation"])==item["source_row"] and int(r["seed"])==item["seed"]
              and item["id"]==uid and item["truth"]==ref["truth"],uid)
        check(float(r["archive_score"])==float(ref["archive_declared_score"])
              and float(r["score"])==item["score"],uid)
        for field,current,previous,count in (
                ("prompt",item["prompt"],prompts[uid],"same_prompts"),
                ("output",item["sha256"],ref["archive_declared_wav_sha256"],"same_waves"),
                ("prediction",item["pred"],ref["archive_declared_pred"],"same_candidates")):
            check(r[field]==current and r["archive_"+field]==previous and r["same_"+field]==str(current==previous),uid)
            total[count]+=int(current==previous)
        if item["pred"]==ref["archive_declared_pred"]:matched.add(uid)
    total["unmatched"]=sorted(int(v["source_row"]) for uid,v in old.items() if uid not in matched)
    check(not pending and total==stats,"AudioSeal 汇总或未复现行号")

def check_archived_fields(archive,folder=DATA):
    from collections import Counter,defaultdict
    key={b:a for a,b in LABELS.items()}
    def table(name):
        with (archive/name).open(encoding="utf-8-sig",newline="") as f:return list(csv.DictReader(f))
    by=defaultdict(Counter)
    changed=[]
    records={}
    labels=("replayed_archive_gate","replayed_new_gate","replayed_archive_name","replayed_new_name",
            "replayed_same_gate","replayed_same_label")
    def delta(x,y):
        if not x or not y:return ""
        check(len(x)==len(y) and set(x+y)<={"0","1"},"旧表字段位宽")
        return " ".join(str(k+1) for k,(u,v) in enumerate(zip(x,y)) if u!=v)
    for v in table("checks.csv"):
        uid=v["id"];old=v["archive_declared_pred"];new=v["new_pred"]
        check(delta(old,new)==v["archive_to_new_bit_changes_1based"] and
              delta(v["truth"],old)==v["archive_error_positions_1based"] and
              delta(v["truth"],new)==v["new_error_positions_1based"],uid)
        records[v["observation"]]=v
        if v["same_prediction_or_status"]=="False":changed.append(v)
        fields=tuple(v[k] for k in labels)
        if v["method"] not in ("VoiceMark","Original","SpeechTokenizer") or not v["archive_declared_score"] or not v["new_score"]:
            check(not any(fields),uid)
            continue
        x=float(v["archive_declared_score"]);y=float(v["new_score"])
        before=key.get(independent_match(old,x)[0]["bit2"],"")
        after=key.get(independent_match(new,y)[0]["bit2"],"")
        same=(x>=.01)==(y>=.01)
        check(fields==(str(x>=.01),str(y>=.01),before,after,str(same),str(before==after)),uid)
        count=by[v["section"]]
        count["replayed_voice_reads"]+=1
        count["replayed_gate_changed"]+=int(not same)
        count["replayed_label_changed"]+=int(before!=after)
    check(changed==table("different-decoding.csv"),"读回差异表")
    spots=table("review-rows.csv")
    check(all(records[k["observation"]]==k for k in spots),"重点对照")
    stats=read(archive/"comparison.json")
    device=stats["archive_device"]
    book=read(folder/"summary.json")
    local=book["devices"]["libri"]
    check(device["new_libri_device"]==(local.get("gpu") or local["cpu"]) and device["new_libri_torch"]==local["torch"]
          and device["new_libri_protocol_sha256"]==book["experiments"]["libri"]["protocol_sha256"],"新旧设备信息")
    check(device["inputs"]=={c:digest(ROOT/"lab"/(c+".jsonl")) for c in ("libri","vctk")},"旧协议清单")
    check(len(set(device["pair_ids"]))==4 and device["device_type"]=="cuda" and
          device["literal_line"]==47 and device["device_call_line"]==52 and
          device["worker_text_occurs_in"]==[device["guard"]] and len(device["file_hashes"])==4 and
          not device["transfer_hash_matches"] and not any(device["named_archives"].values()),"旧材料边界")
    cosy=book.get("audio_controls",{}).get("cosy")
    if cosy or stats.get("audioseal_replay") or not stats["partial"]:
        check(cosy and stats.get("audioseal_replay"),"缺少 AudioSeal 复验对照")
        check_replayed_audio(table("audioseal-replay.csv"),stats["audioseal_replay"],records,cosy)
    if stats.get("mask_replay"):
        with (folder/"mask-matched.csv").open(encoding="utf-8-sig",newline="") as f:
            traced={(v["experiment"],v["id"],v["kind"]):v for v in csv.DictReader(f)}
        primary={(v["id"],v["method"]):v for v in records.values() if v["run"]=="mask8"}
        summary=stats["mask_replay"]
        same=defaultdict(Counter)
        check(len(traced)==summary["rows"]==80 and len(primary)==16,"MaskGCT 旧表核查")
        for r in table("mask-replay.csv"):
            run,uid,kind=r["experiment"],r["id"],r["kind"]
            entry=traced.pop((run,uid,kind))
            ref=primary[uid,"VoiceMark" if kind=="marked" else "Original"]
            check(ref["archive_declared_pred"]==r["archive_prediction"] and
                  ref["archive_declared_wav_sha256"]==r["archive_wave"],uid)
            check(entry["sha256"]==r["current_wave"] and entry["prompt"]==r["current_prompt"] and
                  entry["pred4"]==r["reader4"] and entry["pred5"]==r["reader5"],uid)
            for field,x,y in (("wave","current_wave","archive_wave"),("prompt","current_prompt","archive_prompt"),
                              ("pred4","reader4","archive_prediction"),("pred5","reader5","archive_prediction")):
                check(str(r[x]==r[y])==r["same_"+field],uid)
            check(str(entry["settings_sha256"]==summary["settings_without_source_sha256"])==r["same_settings"],uid)
            for k,v in r.items():
                if k.startswith("same_"):same[run][k]+=int(v=="True")
            same[run]["marked_prompts"]+=int(kind=="marked" and r["same_prompt"]=="True")
            same[run]["n"]+=1
        check(not traced and len(same)==len(summary["groups"])==5,"MaskGCT 对应条数")
        for d in summary["groups"]:
            check(all(d[k]==n for k,n in same[d["experiment"]].items()),"MaskGCT 对应计数")
    if not stats["partial"]:
        check(stats.get("mask_replay"),"缺少 MaskGCT 复验对照")
        exposed={int(r["source_row"]):r for r in records.values() if r["run"]=="cosy_controls" and r["method"]=="AudioSeal"}
        check(set(exposed)==set(range(650,658)) and len({q["id"] for q in exposed.values()})==8,"AudioSeal 旧表范围")
        check(exposed[655]["archive_declared_pred"]==exposed[656]["archive_declared_pred"]=="0101100111110100","旧表重复值")
        check({v["source_row"] for v in spots if v["section"]=="suite"}>={"4","651","653","655","656","745"},"旧表重点行")
    for group,values in by.items():
        check(all(stats["groups"][group][k]==v for k,v in values.items()),group)

def check_validation(folder=DATA,full=False):
    import io,contextlib
    from lab.check_readback import verify as check_readback
    check_readback(folder=folder,full=full)
    from client.check import verify as check_capture
    tests=[]
    for env in ("cpu","cuda"):
        home=ROOT/("validation/loopback-"+env)
        with contextlib.redirect_stdout(io.StringIO()):details=check_capture(home)
        check(details["device"]==env and details["over_threshold"] and details["exact"],"接口 "+env)
        model=read(home/"write.json")["model"]
        for name,h in model["code"].items():
            script=ROOT/("core/vmkit/model.py" if name=="model.py" else "studio/"+name)
            check(digest(script)==h,"验收推理实现版本 "+name)
        tests.append(details)
    check(tests[0]["input_sha256"]==tests[1]["input_sha256"],"验收原音")
    from client.acceptance import inspect as verify_once
    for tag,audio,dev,owner in [("cpu","fresh.flac","cpu",None),("zh","fresh-zh.wav","cuda","VoiceMark")]:
        once=verify_once(ROOT/("validation/one-click-"+tag),ROOT/"tests/fixtures"/audio)
        check(once["device"]==dev and once["exact"] and once["same"] and once["second_gate"] and
              once["second_label"]==owner and once["clean_label"] is None and once["invalid_status"]==400,
              "中英文独立进程验收 "+tag)
    print("两组实测的 HTTP 写入、原音、盲检、异常响应和新进程盲检均已核对。",flush=True)
    from client.spotcheck import check as verify_spot,TITLES
    fixed=verify_spot(ROOT/"validation/spot-pair",folder/"signals.jsonl")
    sample=verify_spot(ROOT/"validation/spot-sample",folder/"signals.jsonl")
    low=verify_spot(ROOT/"validation/spot-gate",folder/"signals.jsonl")
    with (folder/"signals.jsonl").open(encoding="utf8") as lines:
        expected=[v["row"] for v in map(json.loads,lines) if v["bucket"]=="expanded"
                  and v["kind"]=="marked" and v["family"]=="f5pair"
                  and v["truth"]==v["pred"] and v["score"]<.01]
    check(expected==[v["row"] for v in low["rows"]] and len(expected)==2,"低分但编号正确的双路克隆范围")
    print(f"低分但编号正确的双路克隆复检 {low['n']} 条，位串一致 {low['same']} 条，"
          f"过线判断一致 {sum(v['gate_same'] for v in low['rows'])} 条。",flush=True)
    check([v["row"] for v in fixed["rows"]]==[16703,17444] and
          [v["bucket"] for v in sample["rows"]]==list(TITLES),"独立抽检范围")
    print(f"匿名 WAV 复检与归档候选相同的数量为指定行 {fixed['same']}/{fixed['n']}，分组抽检 {sample['same']}/{sample['n']}。",flush=True)
    from client.clone_probe import verify as check_clones
    from client.verify_browser import verify as check_browser
    browser=check_browser(ROOT/"validation/browser-cpu","cpu")
    check(browser["requests"]==6 and browser["checks"]>=28,"浏览器验收")
    browser_gpu=check_browser(ROOT/"validation/browser-gpu","cuda")
    check(browser_gpu["requests"]==10 and browser_gpu["checks"]>=38 and
          browser_gpu["outcomes"]==browser["outcomes"],"浏览器 CUDA 验收")
    print("浏览器导出的三路录音、中英文合成、盲读和转写已核对。CPU 6 次，CUDA 10 次。",flush=True)
    review=check_browser(ROOT/"validation/browser-review","cpu")
    check(review["checks"]>=30 and review["requests"]==6 and
          (ROOT/"validation/browser-review/review.json").is_file(),"换库与分类头建议")
    from client.verify_layers import verify as check_layers
    traces=check_layers(ROOT/"validation/layers")
    check(all(traces[k]["same_wav"] and traces[k]["same_prediction"] for k in ("early3","semantic"))
          and traces["blind"]["same_prediction"],"分层验收")
    print("分层对照的输入、逐帧改变量、信噪比、作者实现比较和盲读已核对。",flush=True)
    from client.verify_short import verify as check_quick
    quick=check_quick(ROOT/"validation/short-cpu")
    check(quick["device"]=="cpu" and quick["same"] and len(quick["clones"])==3,"CPU 短实验")
    print("已核对 CPU 短实验的六个条件、独立检测和三路合成。",flush=True)
    from client.verify_recording import verify as check_recording
    for key in ("chrome","msedge"):
        test=check_recording(ROOT/("validation/capture-"+key))
        check(test["channel"]==key and test["device"]=="cpu" and not test["physical_microphone"],"录音入口 "+key)
    print("两种浏览器的 WAV 模拟采集、停录、写入与盲检已核对。未使用实体麦克风。",flush=True)
    session_ids=set()
    for device,collection in (("cuda","live-clone"),("cpu","live-clone-cpu")):
        here=ROOT/"validation"/collection
        rehearsals=check_clones(here)
        check(len(rehearsals)==3 and all(t["device"]==device for t in read(here/"runs.json")),"现场克隆环境")
        for name,meta in rehearsals.items():
            first=read(here/name/"write/receipt.json")
            second=read(here/name/"blind/receipt.json")
            session_ids.update((first["id"],second["id"]))
            target=first["payload"]
            errors=[i for i,(a,b) in enumerate(zip(target,meta["prediction"]),1) if a!=b]
            clip=first["tracks"][-1]
            check(clip["check"]["errors"]==errors and clip["check"]["correct_bits"]==16-len(errors),
                  device+" "+name+" 现场克隆位错")
            print(f"{device} {name}　正确 {16-len(errors)}/16 位　{meta['metric']} {meta['edits']}/{meta['units']}　"
                  f"盲读{'一致' if meta['same'] else '不同'}　处理 {first['elapsed']:.2f} 秒",flush=True)
    check(len(session_ids)==12,"现场克隆与独立读数的请求编号重复")
    print("已核对两套本机环境的六次现场克隆、语音转写及独立盲读。",flush=True)
    archive=ROOT/"validation/archive"
    check_archived_fields(archive,folder)
    header=read(archive/"comparison.json")
    check(not header["partial"] and header["observations_sha256"]==digest(folder/"signals.jsonl"),"源包对照表版本")
    with (archive/"checks.csv").open(encoding="utf-8-sig",newline="") as f:
        tasks={int(v["observation"]):v for v in csv.DictReader(f)}
    check(len(tasks)==9944,"旧表逐行比较数量")
    with (folder/"signals.jsonl").open(encoding="utf-8") as f:
        for line in f:
            r=json.loads(line)
            if r["bucket"] not in ("direct","suite"):continue
            v=tasks.pop(r["row"])
            check(v["new_sha256"]==r["sha256"] and v["id"]==r["id"] and
                  v["new_pred"]==(r["pred"] or "") and v["new_status"]==r["status"],r["id"])
            if r["status"]!="signal_only":
                match=v["archive_declared_pred"]==v["new_pred"] and v["archive_declared_status"]==v["new_status"]
                check(str(match)==v["same_prediction_or_status"],r["id"])
    check(not tasks,"旧表对照残留记录")
    with (archive/"positive-groups.csv").open(encoding="utf-8-sig",newline="") as f:
        supplied=list(csv.DictReader(f))
    details=header["positive_groups"]
    check(len(supplied)==len(details)==8,"旧表正例分组")
    with (archive/"checks.csv").open(encoding="utf-8-sig",newline="") as f:
        positives=[r for r in csv.DictReader(f) if r["method"]=="VoiceMark" and r["truth"]]
    check({x["group"] for x in details}=={"direct_marked","libri32","vctk12","f5_8","cosy8","mask8",
                "sentences/f5_8","sentences/cosy8"},"旧表分组范围")
    for item,raw in zip(details,supplied):
        key=item["group"]
        part=[r for r in positives if r["section"]==key or r["run"]==key]
        check({k:str(v) for k,v in item.items()}==raw and len(part)==item["n"]==item["bits"]//16,key)
        for tag,field in (("archive","archive_declared_pred"),("rerun","new_pred")):
            diffs=[(int(r[field],2)^int(r["truth"],2)).bit_count() for r in part]
            check(item[tag+"_correct"]==16*len(part)-sum(diffs) and item[tag+"_exact"]==diffs.count(0),key)
        check(item["changed_prediction"]==sum(r["archive_declared_pred"]!=r["new_pred"] for r in part)
              and item["same_wave"]==sum(r["archive_declared_wav_sha256"]==r["new_sha256"] for r in part),key)
    print("两种本机环境的独立请求及归档差异表与本版资料一致。",flush=True)

def check_guides():
    """Local documentation must work from a restored checkout as well."""
    import re
    pages=[ROOT/"README.md",*sorted((ROOT/"docs").glob("*.md"))]
    inventory={v["path"] for v in read_jsonl(ROOT/"locks/source.jsonl")}
    count=0
    for page in pages:
        source=page.read_text(encoding="utf8")
        for value in re.findall(r"\]\(([^)\s]+)\)",source):
            if value.startswith(("https://","http://","#")):continue
            destination=(page.parent/value.split("#")[0]).resolve()
            check(destination.is_relative_to(ROOT) and destination.is_file() and
                  destination.relative_to(ROOT).as_posix() in inventory,
                  page.name+" 中缺少目标文件 "+value)
            count+=1
    guide=pages[0].read_text(encoding="utf8")
    models=read_jsonl(ROOT/"locks/02-core.jsonl")
    core=next(p for p in read(ROOT/"locks/packs.json") if p["group"]=="02-core")
    for row in [*models,core]:
        check(row["sha256"] in guide,"README 核心资源摘要")
    print(f"已核对 {count} 个本地文档链接以及核心权重和压缩包摘要。",flush=True)

def verify(full=False):
    if not __debug__:raise SystemExit("Please disable -O.")
    items=check_locks(full)
    check_guides()
    stats=verify_tables(DATA,full)
    check_validation(DATA,full=full)
    if full:
        from lab.evidence import verify as check_evidence
        from tools.freeze import verify_stamp
        verify_stamp()
        check_evidence()
        from lab.summarize import Build
        with tempfile.TemporaryDirectory(prefix="VoiceMarkCheck-") as tmp:
            tmp=Path(tmp)/"derived"
            Build(ROOT/"records",tmp,full=True).save()
            check({p.name for p in tmp.iterdir()}=={p.name for p in DATA.iterdir()
                  if p.is_file() and p.name.casefold() not in ("desktop.ini","thumbs.db",".ds_store")},"结果表集合")
            for p in tmp.iterdir():
                published=DATA/p.name
                check(published.is_file(),p.name)
                if p.suffix==".json":check(read(p)==read(published),p.name)
                elif p.suffix in (".jsonl",".csv"):
                    check(p.read_text(encoding="utf-8-sig")==published.read_text(encoding="utf-8-sig"),p.name)
                else:check(digest(p)==digest(published),p.name)
    print(f"OK　{items:,} 个文件摘要，{stats['rows']:,} 条主要观测记录。此命令不执行模型推理。",flush=True)

if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--full",action="store_true")
    verify(p.parse_args().full)
