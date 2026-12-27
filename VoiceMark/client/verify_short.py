"""Verify a one-utterance run of the three commands in docs/REPRODUCE.md."""
import argparse,json,sys,wave
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from client.verify_browser import digest,read

def check(ok,label):
    if not ok:raise ValueError("短实验记录未通过核对，"+str(label))
def local(root,rel):
    p=(root/rel).resolve()
    check(p.is_relative_to(root.resolve()) and p.is_file(),rel)
    return p
def lines(p):return [json.loads(x) for x in p.read_text(encoding="utf8").splitlines()]

def proof(root,n):
    cfg=read(root/"protocol.json")
    end=read(root/"complete.json")
    table,protocol=root/"results.jsonl",root/"protocol.json"
    check(end["table_sha256"]==digest(table) and end["protocol_sha256"]==digest(protocol),root.name)
    rows=lines(table)
    check(end["count"]==len(rows)==n,root.name)
    for file,value in cfg["files"].items():check(digest(local(ROOT,file))==value,file)
    return cfg,rows,end["table_sha256"]

def verify(path):
    trial=path/"short-root/trials/dev-clean"
    wave_root=path/"short-clones/dev-clean"
    tested=path/"short-check"
    cfg,items,identity=proof(trial,1)
    item=items[0];key=item["id"]
    check(item==read(trial/("rows/"+key+".json")) and key=="1272-141231-0000","输入与原始逐行文件")
    device=cfg["environment"]["device"]
    spec=lines(ROOT/"lab/dev-clean.jsonl")[0]
    check(spec["id"]==key and spec["input_sha256"]==item["input_sha256"],"原始录音摘要")
    tracks={r["kind"]:r for r in item["traces"]}
    roles=("clean","unknown","registered")
    check(len(item["traces"])==len(tracks)==6 and set(tracks)=={s+v for s in ("","opus_") for v in roles},"六个条件")
    def value(r):
        check(len(r["pred"])==16 and set(r["pred"])<={"0","1"} and 0<=r["score"]<=1,r["kind"])
    for k,track in tracks.items():
        role=k.removeprefix("opus_")
        value(track)
        check(track["truth"]==spec.get(role),k)
        f=local(trial,track["file"])
        check(digest(f)==track["file_sha256"],k)
        with wave.open(str(f),"rb") as wav:
            check(wav.getnframes()==track["samples"] and wav.getframerate()==16000 and wav.getnchannels()==1,k)
        if k.startswith("opus_"):check(digest(local(trial,track["opus"]))==track["opus_sha256"],k)
    request=read(tested/"receipt.json")
    check(request["action"]=="detect" and device==request["model"]["environment"]["device"],"独立请求")
    track,=request["tracks"]
    check(not track.get("check") and digest(tested/"tested.wav")==request["source"]["sha256"]==
          tracks["registered"]["file_sha256"]==track["sha256"],"独立复检输入")
    s,clips,shash=proof(wave_root/"synth",3)
    t,reads,_=proof(wave_root/"read",3)
    check(s["direct_reference"]==t["direct_reference"]==identity and t["source_table"]==shash,"两次处理关联")
    check(s["environment"]["device"]==t["environment"]["device"]==device and s["sentence_case"] is True,"实验环境")
    check(len({(v["seed"],v["ref_text"],v["target_text"],v["target_id"]) for v in clips})==1,"文字与随机种子")
    outputs=[]
    check({v["kind"] for v in clips}==set(roles),"克隆条件")
    for clip,out in zip(clips,reads):
        kind=clip["kind"];tr=tracks[kind]
        check(clip["id"]==out["id"]==key and out["kind"]==kind and clip["prompt_sha256"]==tr["file_sha256"],kind)
        check(clip["prompt"]==tr["file"] and clip["seconds"]>0 and out["seconds"]>0,kind)
        for name,r in (("synth",clip),("read",out)):
            check(read(wave_root/name/"rows"/(key+"_"+kind+".json"))==r,kind)
        check(clip["sha256"]==out["sha256"]==digest(local(wave_root/"synth",clip["file"])),kind)
        value(out)
        outputs.append(dict(kind=kind,truth=tr["truth"],prediction=out["pred"],score=out["score"],
                            compared=out["pred"]==tr["truth"] if tr["truth"] else None,seconds=clip["seconds"]))
    logs=path/"short-clones/logs"
    history=lines(logs/"history.jsonl")
    check([v["stage"] for v in history]==["synth","read"],"单次短实验日志")
    for e in history:
        check(e["exit"]==0 and e["reference"]==identity and digest(local(logs,e["log"]))==e["log_sha256"],"执行记录")
    return dict(id=key,device=device,conditions=len(tracks),detection=track["prediction"],
                same=track["prediction"]==tracks["registered"]["pred"],clones=outputs)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder",type=Path)
    print(json.dumps(verify(p.parse_args().folder),indent=2))
