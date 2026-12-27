"""Sample archived VoiceMark WAVs by seed or observation number; re-read in a separate process."""
from pathlib import Path
import argparse,collections,datetime as dt,hashlib,json,math,re,secrets,shutil,subprocess,sys,wave
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from client.check import require,read,save
from tools.restore import checksum,safe_name

DATA=ROOT/"data/signals.jsonl"
SHOW=ROOT/"samples/showcase"
WAVS=ROOT/"records"
TITLES={"direct":"直接写入与原音","suite":"原实验复测","mechanism":"层干预",
        "open":"十标签","registry":"百标签","expanded":"F5 扩展"}

def pool(index,compact):
    allowed={r["sha256"] for r in read(SHOW/"index.json")} if compact else None
    valid={}
    with index.open(encoding="utf8") as f:
        for i,line in enumerate(f,1):
            r=json.loads(line)
            require(r["row"]==i,"索引行号")
            if r["method"]!="VoiceMark" or r["status"]!="decoded":continue
            if allowed is not None and r["sha256"] not in allowed:continue
            valid[i]={k:r[k] for k in ("row","bucket","corpus","kind","id","file","sha256","truth","pred","score")}
    require(valid,"未找到可读回的 VoiceMark 条目")
    return valid

def selection(index,mode,compact):
    valid=pool(index,compact)
    picked=[]
    counts=collections.Counter(r["bucket"] for r in valid.values())
    if set(mode)=={"seed"}:
        seed=mode["seed"]
        require(isinstance(seed,str) and seed.strip() and len(seed)<=200 and seed.isprintable(),"需使用 1 至 200 个可打印字符作种子")
        def order(r):
            key=f"{seed}\n{r['bucket']}\n{r['row']}"
            return hashlib.sha256(key.encode("utf8")).digest()
        for k in TITLES:
            if counts[k]:
                picked.append(min((r for r in valid.values() if r["bucket"]==k),key=order))
    elif set(mode)=={"rows"}:
        items=mode["rows"]
        require(1<=len(items)<=999 and len(set(items))==len(items),"请提供 1 至 999 个不同的行号")
        for i in items:
            require(type(i)==int and i in valid,f"第 {i} 行不属于本次可抽检的 VoiceMark 解码记录。请确认行号与 05 录音包。")
            picked.append(valid[i])
    else:raise ValueError("未知抽检方式")
    return dict(mode=mode,compact=compact,available=dict(counts),index=checksum(index),
                sampler=checksum(Path(__file__)),rows=[r["row"] for r in picked],
                digests=[r["sha256"] for r in picked]),picked

def verify_blind(path,source,obs):
    require(obs["wav"]==path.name and obs["sha256"]==source["sha256"]==checksum(path),"抽检 WAV "+path.name)
    with wave.open(str(path)) as w:
        sr=w.getframerate()
        require(w.getnchannels()==1 and w.getsampwidth()==2 and w.getnframes()==obs["samples"] and
                sr==obs["rate"] and sr in (16000,22050,24000) and obs["samples_16k"]==(w.getnframes()*16000+sr-1)//sr,"采样信息")
    scores=obs["frames"]
    require(scores and all(0<=s<=1 for s in scores) and 0<=obs["score"]<=1 and
            abs(obs["score"]-sum(scores)/len(scores))<2e-6 and obs["seconds"]>0,"逐帧分数")
    logits=obs["logits"]
    require(len(logits)==4 and all(len(v)==16 and all(math.isfinite(t) for t in v) for v in logits),"分类输出")
    bits="".join(f"{v.index(max(v)):04b}"[::-1] for v in logits)
    require(obs["pred"]==bits and re.fullmatch("[01]{16}",source["pred"]),"按最低位优先还原读数")
    different=lambda u,v:[i for i,(a,b) in enumerate(zip(u,v),1) if a!=b]
    truth=source["truth"]
    return dict(**{k:source[k] for k in ("row","bucket","corpus","id","kind","file","truth")},
               wav=path.name,sha256=obs["sha256"],published=source["pred"],read=bits,
               published_score=source["score"],score=obs["score"],score_delta=obs["score"]-source["score"],
               gate_same=(obs["score"]>=.01)==(source["score"]>=.01),
               changed_positions=different(source["pred"],bits),
               errors_against_truth=different(truth,bits) if truth is not None else None)

def compare(folder,picked):
    p=folder/"blind"
    result=read(p/"blind.json")
    require(set(v.name for v in p.iterdir())=={"blind.json",*(f"{i+1:03}.wav" for i in range(len(picked)))},"盲读目录")
    require(len(picked)==len(result["readings"]) and result["started"]<=result["finished"] and result["pid"]>0,"盲读记录")
    weights=read(ROOT/"core/configs/assets.lock.json")["voicemark"]
    expected={r["path"]:r["sha256"] for r in weights["files"] if r["path"].endswith((".pt",".pth"))}
    require(result["revision"]==weights["revision"] and result["weights"]==expected,"核心权重")
    require(result["code"]=={k:checksum(ROOT/k) for k in ("client/read_wavs.py","studio/replica.py","core/vmkit/model.py")},"读取代码")
    rows=[verify_blind(p/f"{i:03}.wav",r,obs) for i,(r,obs) in enumerate(zip(picked,result["readings"]),1)]
    return dict(plan=checksum(folder/"selection.json"),blind=checksum(p/"blind.json"),
                device=result["environment"]["device"],rows=rows,n=len(rows),
                same=sum(not v["changed_positions"] for v in rows),gate_same=sum(v["gate_same"] for v in rows),
                maximum_score_change=max(abs(v["score_delta"]) for v in rows))

def check(folder,index=DATA):
    plan=read(folder/"selection.json")
    expected,picked=selection(index,plan["mode"],plan["compact"])
    require(plan==expected,"抽样范围、随机种子或行号")
    result=compare(folder,picked)
    require(result==read(folder/"comparison.json"),"逐行对照")
    return result

def run(folder,mode,device,compact=False,index=DATA):
    if any((p/"FROZEN.json").exists() for p in [folder,*folder.parents]):
        raise ValueError("请将新结果保存到 runs 下")
    require(not folder.exists(),"目录已存在，请为这次结果另选目录")
    plan,picked=selection(index,mode,compact)
    print("本次范围", "精选样例" if compact else "全量归档",sum(plan["available"].values()),"条 VoiceMark 记录")
    print("抽样方式",mode," 行号",plan["rows"],flush=True)
    p=folder/"blind"
    folder.mkdir(parents=True,exist_ok=False)
    save(folder/"selection.json",plan)
    p.mkdir()
    for i,r in enumerate(picked,1):
        home=SHOW if compact else WAVS
        src=home/(r["sha256"]+".wav" if compact else safe_name(r["file"]))
        require(src.resolve().is_relative_to(home.resolve()) and src.is_file() and checksum(src)==r["sha256"],"原始录音 "+r["file"])
        shutil.copyfile(src,p/f"{i:03}.wav")
    print("新进程仅接收设备参数和按顺序编号的 WAV，开始盲读。",flush=True)
    subprocess.run([sys.executable,"-B","-u","-X","utf8",str(ROOT/"client/read_wavs.py"),device],
                   cwd=p,stdin=subprocess.DEVNULL,check=True)
    result=compare(folder,picked)
    save(folder/"comparison.json",result)
    return check(folder,index)

def display(folder,r):
    print("\n设备",r["device"].upper(),"　候选一致",f"{r['same']}/{r['n']}","　过线判断一致",f"{r['gate_same']}/{r['n']}",
          "　分数最大绝对变化",f"{r['maximum_score_change']:.7g}")
    for v in r["rows"]:
        err=v["errors_against_truth"]
        note="无写入真值" if err is None else ("全部读对" if not err else "与写入值不同的位置 "+", ".join(map(str,err)))
        print(f"  #{v['row']}　{TITLES[v['bucket']]}　{v['id']}　{v['kind']}")
        print(f"    发布 {v['published']}   {v['published_score']:.7f}     复检 {v['read']}   {v['score']:.7f}")
        print("    "+("读数有变化" if v["changed_positions"] else "读数一致")+"　"+note)
    print("读数一致只说明复检与发布版相符。编号是否读对还要与写入真值比较。")
    print("文件位置",folder)

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    group=ap.add_mutually_exclusive_group()
    group.add_argument("--rows",nargs="+",type=int,help="本版数据索引行号，正整数，空格分隔")
    group.add_argument("--seed",help="自定的抽样种子，默认每次随机生成")
    group.add_argument("--verify",type=Path,help="只检查本次保存的记录，不运行推理")
    ap.add_argument("--showcase",action="store_true",help="在精选样例中抽检")
    ap.add_argument("--device",choices=("auto","cpu","cuda"),default="auto")
    ap.add_argument("--out",type=Path)
    a=ap.parse_args()
    if a.verify and (a.out or a.showcase):ap.error("--verify 只需指定实测目录")
    if not __debug__:ap.error("请使用普通模式运行")
    if a.verify:
        dest=a.verify.resolve()
        r=check(dest)
    else:
        dest=(a.out or ROOT/"runs"/("spot-"+dt.datetime.now().strftime("%Y%m%d-%H%M%S-")+secrets.token_hex(3))).resolve()
        mode={"rows":a.rows} if a.rows else {"seed":secrets.token_hex(8) if a.seed is None else a.seed}
        compact=a.showcase or not (WAVS/"trials").is_dir()
        r=run(dest,mode,a.device,compact)
    display(dest,r)

if __name__=="__main__":
    try:main()
    except (OSError,ValueError,KeyError,subprocess.SubprocessError) as e:raise SystemExit("抽检未完成，"+str(e))
