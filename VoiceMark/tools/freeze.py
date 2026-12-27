"""Link a finished measurement tree to its derived tables before creating the local offline volumes."""
import argparse
import datetime
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"core")]
from tools.restore import checksum,ensure
from lab.verify import read
RECORDS=ROOT/"records"
DATA=ROOT/"data"
STAMPS=(RECORDS/"FROZEN.json",RECORDS/"suite/FROZEN.json")
SOURCES=("trials","independent","mechanism","crossdevice","suite","threads","content","registry100","scale",
         "uppercase","cpu","read_cpu","read_gpu","open_read_cpu","open_read_gpu","suite_read","audioseal","factor","support","second_asr","reference")
TABLES=("summary.json","signals.jsonl","cases.json")

def binding():
    exp=read(DATA/"summary.json")
    ensure(exp["complete"] and "incomplete" not in exp,"需要完整的本地实验")
    ensure(sum(exp["groups"].values())==exp["rows"]==35830,"观测数量不符")
    ensure(all((RECORDS/name).is_dir() for name in SOURCES),"缺少原始记录")
    ensure(exp["format_check"]["comparisons"]==2190,"全大写对照数量不符")
    ensure(exp["factor"]["observations"]==584 and exp["factor"]["speakers"]==73,"F5 文本分项数量不符")
    ensure(exp["support"]["rows"]==16290 and len(exp["support"]["arms"])==8,"分类权重复验范围不全")
    ensure(exp["second_asr"]["observations"]==13660 and len(exp["second_asr"]["groups"])==26
           and len(exp["second_asr"]["arms"])==7,"英文转写对照未完成")
    ensure(len(exp["target_balance"])==8,"目标句复核范围不全")
    ref=exp["reference"]
    ensure(ref["pairs"]==406 and ref["observations"]==812,"提示裁剪复验范围不全")
    controls=exp["audio_controls"]
    ensure(controls["cosy"]["rows"]==34 and
           {(r["role"],r["n"]) for r in controls["paired"]["groups"] if r["corpus"]=="dev"}==
           {("clean",730),("marked",730)},"AudioSeal 对照数量不符")
    hashes={p:checksum(DATA/p) for p in (*TABLES,"f5-text-pairs.csv","f5-text-effect.csv","audioseal-pairs.csv",
                       "audioseal-counts.csv","audioseal-candidates.csv","audioseal-cosy.csv","audioseal-sensitivity.csv",
                       "f5-factor-records.csv","f5-factor-conditions.csv","f5-factor-effects.csv","f5-factor-contrasts.csv","support-observations.csv",
                       "support-metrics.csv","support-intervals.csv","support-ratios.csv",
                       "f5-target-balance.csv","f5-target-usage.csv","second-transcripts.csv","second-asr.csv")}
    from lab.reference_report import TABLES as reference_tables
    for p in reference_tables:hashes[p]=checksum(DATA/p)
    anchors=("reference/logs/history.jsonl","suite/logs/runs.jsonl","threads/logs/runs.jsonl","scale/logs/history.jsonl",
             "uppercase/scale/logs/history.jsonl","suite_read/complete.json","registry100/complete.json","audioseal/logs/runs.jsonl","factor/logs/history.jsonl")
    logs={p:checksum(RECORDS/p) for p in anchors}
    for name,stage in ref["evidence"]["stages"].items():
        path="reference/"+name+"/complete.json"
        logs[path]=checksum(RECORDS/path)
        ensure(logs[path]==stage["complete_sha256"],path)
    for name in ("support","second_asr"):
        for arm,record in exp[name]["arms"].items():
            p=name+"/"+arm+"/complete.json"
            logs[p]=checksum(RECORDS/p)
            ensure(logs[p]==record["complete_sha256"],arm)
    return dict(schema=1,observation_rows=exp["rows"],groups=exp["groups"],tables=hashes,anchors=logs,
                message="本机实测归档。重跑请选择新的 runs 子目录。")

def verify_stamp():
    target=binding()
    first=read(STAMPS[0])
    ensure(first==read(STAMPS[1]),"两个归档标记不一致")
    when=datetime.datetime.fromisoformat(first.pop("sealed_utc"))
    ensure(when.utcoffset()==datetime.timedelta(0) and first==target,"记录与发布表不符")
    print("完整观测索引与两份归档标记一致。",flush=True)

def freeze():
    from lab.evidence import verify
    from lab.verify import check_validation
    ensure(not any(p.exists() for p in STAMPS),"归档标记已存在，请保留已有版本。")
    target=binding()
    verify()
    check_validation()
    for path in RECORDS.rglob("*"):
        if path.name=="PAUSE" or path.suffix.lower() in (".part",".tmp",".lock",".writing"):
            raise ValueError("有尚未结束的阶段 "+str(path.relative_to(RECORDS)))
    target["sealed_utc"]=datetime.datetime.now(datetime.timezone.utc).isoformat()
    text=json.dumps(target,ensure_ascii=False,indent=2)+"\n"
    for path in STAMPS:
        with path.open("x",encoding="utf8",newline="\n") as f:f.write(text)
    verify_stamp()

if __name__=="__main__":
    if not __debug__:raise SystemExit("Do not use Python -O")
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write",action="store_true",help="Seal a verified and finished local measurement tree")
    options=parser.parse_args()
    if options.write:freeze()
    else:verify_stamp()
