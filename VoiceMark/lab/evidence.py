"""Independent consistency checks for pipeline receipts, CPU segments and listening stimuli."""
from collections import Counter
from pathlib import Path
from datetime import datetime
import base64,hashlib,sys,json,math,random
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"core")]
from lab.trial import read,sha
from lab.pipeline import PHASES,Series
from vmkit.common import read_jsonl

def check(ok,why):
    if not ok:raise ValueError("批次凭证不一致，"+str(why))

def normal(s):
    return str(s).replace("\\","/")

def scheduled(suite):
    # Materialize the exact command list with a non-executing recorder.
    jobs=[]
    class Plan(Series):
        def __init__(self):
            self.root=suite
            self.base=suite/"libri32"
            self.edits=suite/"edits8"
        def one(self,group,step,*args):
            def local(arg):
                return normal(arg).replace(normal(suite),"{OUT}").replace(normal(ROOT),"{PROJECT}")
            jobs.append(tuple(local(s) for s in [group,step,*args]))
    plan=Plan()
    for phase in PHASES:getattr(plan,phase)()
    return Counter(jobs)

def verify_steps(suite,partial=False,schedule=None):
    logs=suite/"logs"
    runs=read_jsonl(logs/"runs.jsonl")
    seen=set()
    completed=Counter()
    failed=[]
    if schedule is None:schedule=scheduled(suite)
    for rec in runs:
        cmd=rec["command"]
        tag=rec["log"]
        path=suite/tag
        check(path.parent==logs and tag not in seen and path.suffix==".txt",tag)
        seen.add(tag)
        check(sha(path)==rec["log_sha256"] and sha(ROOT/"lab/stage.py")==rec["worker_sha256"],tag)
        check(cmd[:4]==["-B","-X","utf8","-u"] and normal(cmd[4])=="{PROJECT}/lab/stage.py",tag)
        step=rec["step"]
        check([rec["group"],step]==cmd[5:7],tag)
        exact=tuple(map(normal,cmd[5:]))
        check(exact in schedule,"执行参数 "+tag)
        source=ROOT/"core"/step if step.endswith(".py") else ROOT/(step.replace(".","/")+".py")
        if not source.exists():source=ROOT/"core"/(step.replace(".","/")+".py")
        check(sha(source)==rec["script_sha256"],"脚本摘要 "+tag)
        elapsed=(datetime.fromisoformat(rec["end"])-datetime.fromisoformat(rec["start"])).total_seconds()
        check(math.isfinite(rec["seconds"]) and rec["seconds"]>0 and elapsed>=0 and abs(elapsed-rec["seconds"])<10,tag)
        if rec["exit"]==0:
            text=path.read_text(encoding="utf-8")
            check(f"Environment {rec['group']} | {step} | " in text,tag)
            completed[exact]+=1
        else:failed.append(tag)
    if not partial:
        check(not schedule-completed,"缺少成功运行的阶段 "+str(list((schedule-completed).elements())))
        check({p.relative_to(suite).as_posix() for p in logs.glob("*.txt")}==seen,"未登记的运行日志")
    return dict(planned=sum(schedule.values()),completed=sum(completed.values()),failed=failed)

def check_segments(records,partial=False):
    parent=records/"cpu/segments"
    history=read_jsonl(parent/"history.jsonl")
    logs=set()
    last=0
    initial=parent/"initial-63.txt"
    if initial.exists():
        check("Safe stop." in initial.read_text(encoding="utf-8-sig",errors="replace"),"首批停止记录")
        last=63
        logs.add(initial.name)
    for batch in history:
        tag=batch["logfile"]
        path=parent/tag
        check(path.parent==parent and tag not in logs and sha(path)==batch["log_sha256"],tag)
        logs.add(tag)
        check(batch["group"]=="open" and batch["device"]=="cpu" and batch["begin"]==last,tag)
        check(batch["source"]==sha(ROOT/"lab/trial.py") and batch["runner"]==sha(ROOT/"lab/bounded.py"),tag)
        text=path.read_text(encoding="utf8")
        check("Begin open 640 " in text and "'device': 'cpu'" in text,tag)
        check(last<batch["completed"]<=640 and batch["exit"] in (0,75),tag)
        last=batch["completed"]
        check("Safe stop." in text if batch["exit"]==75 else "Complete open " in text,tag)
    if not partial:
        check(last==640 and history[-1]["exit"]==0 and len(list((records/"cpu/open/rows").glob("*.json")))==last,last)
        check(logs=={p.name for p in parent.glob("*.txt")},"分段运行日志缺失")
    return last

def check_scale_history(records,partial=False,first_round=False):
    """Verify segment continuity, prompts, actual invocation and blind-read dependencies."""
    from lab.scale import ALL
    from lab.trial import manifest,DIRECT
    top=(records/"uppercase" if first_round else records)/"scale"
    logs=top/"logs";index=logs/"history.jsonl"
    names=("dev-clean","dev-other") if first_round else ALL
    worker="lab/scale.py" if first_round else "lab/scale_v2.py"
    runner="lab/scale_run.py" if first_round else "lab/scale_run_v2.py"
    if partial and not index.exists():return (0,0,0,[])
    expected={(k,s):len(manifest(k))*(2 if k in DIRECT else 3) for k in names for s in ("synth","read")}
    current=Counter()
    seen=set()
    done=set()
    failed=[]
    lock={}
    for batch in read_jsonl(index):
        tag=batch["log"]
        path=logs/tag
        name=batch["corpus"];stage=batch["stage"]
        key=(name,stage);base=top/name/stage
        check(key in expected and path.parent==logs and tag not in seen and path.suffix==".txt" and
              tag.startswith(f"{name}_{stage}_"),tag)
        seen.add(tag)
        total=expected[key]
        n=batch["begin"];m=batch["completed"]
        check(batch["total"]==total and n==current[key] and 0<=n<=m<=total,tag)
        check(stage=="synth" or (name,"synth") in done,"读回早于合成 "+tag)
        check(batch["worker"]==sha(ROOT/worker) and batch["runner"]==sha(ROOT/runner),tag)
        check(batch["log_sha256"]==sha(path) and datetime.fromisoformat(batch["ended"])>=datetime.fromisoformat(batch["started"]),tag)
        if name not in lock:lock[name]=sha(records/"trials"/name/"results.jsonl")
        check(batch["reference"]==lock[name],tag)
        args=list(map(normal,batch["command"]))
        head=["-B","-X","utf8","-u","{PROJECT}/"+worker,stage,name,"--out","{OUT}","--trials","{TRIALS}","--device"]
        check(args[:len(head)]==head and args[12] in ("auto","cpu","cuda") and
              args[13]=="--threads" and 1<=int(args[14])<=32 and args[15]=="--resume",tag)
        check(args[16:]==[] if stage=="read" else len(args)==18 and args[16]=="--max-new" and int(args[17])>0,tag)
        if stage=="synth":check(m-n<=int(args[17]),tag)
        status=batch["exit"]
        text=path.read_text(encoding="utf-8")
        if m>n or status==0:
            proto=read(base/"protocol.json")
            env=proto["environment"]
            check(env["threads"]==int(args[14]) and args[12] in ("auto",env["device"]),tag)
            check(proto["version"]==(1 if first_round else 2),tag)
            check(proto["count"]==total and proto["direct_reference"]==lock[name],tag)
            check(f"{name} {stage} {total} {env['device']}" in text,tag)
            if m>n:
                # Only verify the extant row files. Completed groups are tied to full manifests at publication.
                check(len(list((base/"rows").glob("*.json")))>=m,tag)
        if status==0:
            marker=read(base/"complete.json")
            check(m==total and marker["count"]==total and marker["table_sha256"]==sha(base/"results.jsonl") and
                  marker["protocol_sha256"]==sha(base/"protocol.json"),tag)
            check(f"Complete {name} {stage} {total} {marker['table_sha256']}" in text,tag)
            done.add(key)
        elif status==75:
            check(m<total,tag)
            if stage=="synth" and m-n==int(args[17]):check("Segment complete." in text,tag)
        else:failed.append(tag)
        current[key]=m
    if not partial:
        check(done==set(expected) and dict(current)==expected,"无法核实全部合成和读回")
        check(seen=={p.name for p in logs.glob("*.txt")},"扩展克隆日志未入册")
    return (len(seen),sum(v for (_,s),v in current.items() if s=="synth"),
            sum(v for (_,s),v in current.items() if s=="read"),failed)

def check_stimuli(suite):
    home=suite/"listening"
    key=read(home/"key.json")
    template=(ROOT/"core/listening.html").read_text(encoding="utf8")
    before,after=template.split("/*MATERIAL*/")
    html=(home/"SMOS.html").read_text(encoding="utf8")
    check(html.startswith(before) and html.endswith(after),"试听页面结构")
    code,items,orders=json.loads(html[len(before):-len(after)])
    check(len(items)==len(key["stimuli"])==40 and len(orders)==15,"听评材料数量")
    check(key["order"]==orders and all(sorted(row)==list(range(40)) for row in orders),"听评顺序")
    check(len({tuple(x) for x in orders})==15,"随机化顺序重复")
    check(len({s["key"] for s in key["stimuli"]})==40,"重复的盲听项")
    check(code==key["code"]==hashlib.sha256(json.dumps([key["stimuli"],orders]).encode()).hexdigest()[:16],code)
    sources={}
    for corpus,n in (("libri32",8),("vctk12",2)):
        loc=suite/corpus
        ids=[r["id"] for r in read(loc/"protocol.json")["manifest"]]
        random.Random(2025).shuffle(ids)
        raw={(r["id"],r["condition"]):r["audio_sha256"] for r in read_jsonl(loc/"results.jsonl")}
        q=read_jsonl(suite/("quality_"+corpus)/"measurements.jsonl")
        other={(r["id"],r["method"],r["condition"]):r["sha256"] for r in q}
        for uid in ids[:n]:
            for method,h in [("VoiceMark",raw[uid,"wm_identity"]),("SpeechTokenizer",raw[uid,"codec_reconstruction"]),
                      ("EnCodec",other[uid,"Original","encodec"]),("AudioSeal",other[uid,"AudioSeal","identity"])]:
                sources[corpus,uid,method]=(raw[uid,"original"],h)
    for entry,stim in zip(items,key["stimuli"]):
        observed=tuple(hashlib.sha256(base64.b64decode(s,validate=True)).hexdigest() for s in entry[1:])
        target=sources.pop((stim["corpus"],stim["id"],stim["method"]))
        check(observed==target==(stim["ref"],stim["wav"]),stim["key"])
        check(entry[0]==stim["key"]==hashlib.sha256("".join(target).encode()).hexdigest()[:18],stim["key"])
    check(not sources,"漏听评条目")
    return len(items)

def verify(records=ROOT/"records",partial=False):
    if not __debug__:raise SystemExit("Please disable -O")
    suite=records/"suite"
    commands=verify_steps(suite,partial)
    if (records/"threads/logs/runs.jsonl").is_file() or not partial:
        from lab.thread_report import thread_schedule
        job=records/"threads"
        other=verify_steps(job,partial,thread_schedule(job,suite))
        print(f'MaskGCT 追加复验成功步骤 {other["completed"]} / {other["planned"]}，记录失败 {len(other["failed"])}。',flush=True)
    count,waves,reads,failures=check_scale_history(records,partial)
    print(f"F5 扩展已归档 {count} 段，合成 {waves} 条，读回 {reads} 条，异常退出 {len(failures)} 次。",flush=True)
    count,waves,reads,failures=check_scale_history(records,partial,first_round=True)
    print(f"F5 全大写对照已归档 {count} 段，合成 {waves} 条，读回 {reads} 条，异常退出 {len(failures)} 次。",flush=True)
    segments=check_segments(records,partial)
    print(f'运行凭证已查验，计划 {commands["planned"]} 个子任务，成功记录 {commands["completed"]} 份，失败日志 {len(commands["failed"])} 份，CPU 复验 {segments} 条。',flush=True)
    if not partial or (suite/"listening/SMOS.html").is_file():
        n=check_stimuli(suite)
        print(f"已核对 {n} 对盲听文件和顺序，未把听评材料计作主观分数。",flush=True)
    return commands
if __name__=="__main__":verify()
