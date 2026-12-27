"""Validate downloaded browser results offline. Requires only the Python standard library."""
from pathlib import Path
import argparse,hashlib,json,sys,wave
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from studio.decision import evaluate,WORDS
from client.check import BITS,DEFAULT

def read(p):
    return json.loads(p.read_text(encoding="utf8"))
def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def need(test,why):
    if not test:raise ValueError("浏览器验收记录不一致，"+str(why))

def check_speech(folder,item,zh):
    from lab.verify import content_edits
    lang="zh" if zh else "en"
    sample="mandarin" if zh else "libri"
    info=next(x for x in read(ROOT/"samples/index.json") if x["key"]==sample)
    speech=item["speech"]
    tracks=item["tracks"]
    control=item["clone"]
    need(digest(ROOT/("samples/"+sample+".wav"))==item["source"]["sha256"],lang)
    generated=folder/("clone-"+lang+".wav")
    need(digest(generated)==tracks[-1]["sha256"] and control["reference_sha256"]==tracks[1]["sha256"],lang)
    with wave.open(str(generated),"rb") as wav:
        need((wav.getnchannels(),wav.getsampwidth(),wav.getframerate(),wav.getnframes())==
             (1,2,16000,tracks[-1]["samples"]),"克隆下载格式")
    need(speech["model"]["language"]==lang and -1.00001<=speech["cosine"]<=1.00001,lang)
    for path,h in speech["code"].items():need(digest(ROOT/path)==h,path)
    if zh:
        lines=(ROOT/"third_party/OpenCC/TSCharacters.txt").read_text(encoding="utf8").splitlines()
        table={t.split("\t")[0]:t.split("\t")[1].split()[0] for t in lines}
        def fold(x):return "".join(table.get(c,c) for c in x)
    for title,key,t in (("source","ref",tracks[0]),("clone","target",tracks[-1])):
        ref=info[key]
        used=ref.capitalize()+"." if key in control["formatted"] else ref
        need(hashlib.sha256(ref.encode()).hexdigest()==control["original_text_sha256"][key] and
             hashlib.sha256(used.encode()).hexdigest()==control[key+"_sha256"],"朗读文本")
        x=speech["readings"][title]
        need(x["sha256"]==t["sha256"] and x["samples"]==t["samples"] and
             content_edits(used,x["transcript"],zh)==(x["units"],x["recognized"],x["edits"]),"原字形核对")
        if zh:
            y=x["folded"]
            need(fold(x["transcript"])==y["transcript"] and
                 content_edits(fold(used),y["transcript"],True)==(y["units"],y["recognized"],y["edits"]),"繁简核对")

def verify(folder,device=None):
    meta=read(folder/"browser.json")
    need(meta["channel"] in ("chrome","msedge") and meta["version"] and meta["time"]<meta["completed"],"浏览器")
    need("both decisions visible side by side" in meta["checks"] and
         "decision rationale comes from the measured distances" in meta["checks"],"三路归属依据")
    actions=meta["actions"]
    need([a["action"] for a in actions[:6]]==["embed","detect","edit","detect","embed","pair"],"步骤")
    need(len(actions) in (6,8,10) and [v["action"] for v in actions[6:]]==["clone","detect"]*((len(actions)-6)//2),"步骤数量")
    data=[];ids=set()
    for i,event in enumerate(actions):
        key=event["action"]
        item=read(folder/("receipt-"+key+"-"+str(i)+".json"))
        need(item["id"] not in ids and item["action"]==key and item["source"]["sha256"]==event["source"],i)
        ids.add(item["id"])
        if device is not None:need(item["model"]["environment"]["device"]==device,"运行设备")
        end=item["tracks"][-1]
        need(end["sha256"]==event["target"] and end["prediction"]==event["bits"] and end["score"]==event["score"],key)
        need(item["elapsed"]==event["seconds"] and item["elapsed"]>0,"时间")
        for track in item["tracks"]:
            sc=track["score"];frames=track["frame_scores"]
            need(frames and abs(sc-sum(frames)/len(frames))<1e-5 and all(0<=x<=1 for x in frames),"逐帧均值")
            bits=track.get("check",{}).get("expected")
            comparison=evaluate(sc,track["prediction"],bits)
            need(all(track[k]==v for k,v in comparison.items()),"标签规则")
            for head in track["symbols"]:
                j=head["head"]-1
                need(head["decoded"]==int(track["prediction"][4*j:4*j+4][::-1],2),"分类头")
        data.append(item)
    write,blind,edited,again,zh,pair=data[:6]
    original=digest(DEFAULT)
    need(write["source"]["sha256"]==original==pair["source"]["sha256"],"未进入主清单的样本")
    need(write["payload"]==pair["unknown"]==BITS and BITS not in WORDS and pair["payload"] in WORDS,"编号")
    need(digest(folder/"marked.wav")==write["tracks"][1]["sha256"]==blind["source"]["sha256"],"另存后重新上传")
    need(not blind["tracks"][0].get("check") and not again["tracks"][0].get("check"),"独立请求")
    need(blind["tracks"][0]["sha256"]==edited["source"]["sha256"] and
         edited["tracks"][-1]["sha256"]==again["source"]["sha256"],"处理与复检")
    need(zh["source"]["sha256"]==digest(ROOT/"samples/mandarin.wav"),"普通话对照")
    need(len(pair["tracks"])==3 and pair["tracks"][1]["sha256"]==digest(folder/"marked.wav"),"配对输入")
    for v,k in zip(pair["tracks"],("clean","unknown","registered")):
        f=folder/("challenge-"+k+".wav")
        need(v["condition"]==v["kind"]==k and v["chain"]=="raw" and v["sha256"]==digest(f),k)
        with wave.open(str(f),"rb") as wav:
            need(wav.getnchannels()==1 and wav.getsampwidth()==2 and wav.getframerate()==16000 and
                 wav.getnframes()==v["samples"],k)
        expected=None if k=="clean" else pair["unknown"] if k=="unknown" else pair["payload"]
        need(v.get("check",{}).get("expected")==expected,"写入真值")
        for alg in ("demo","improved"):
            match=v[alg]["bits"]
            verdict="reject" if not match else "hit" if k=="registered" and expected==match else "wrong"
            need(verdict==v["outcomes"][alg],"误认、命中与拒绝")
    if "one-bit neighbor rejected by class weights" in meta["checks"]:
        from studio.review import compare
        report=read(folder/"review.json")
        require_all=[v["sha256"] for v in write["tracks"]]
        need(report["source_request"]==write["id"] and report["track_sha256"]==require_all,"换库输入")
        matrix=[[s["values"] for s in t["symbols"]] for t in write["tracks"]]
        need(report["weights"]==matrix and len(report["labels"])==1,"分类头权重")
        original=write["tracks"][-1]["prediction"]
        other=report["labels"][0]["bits"]
        need(other==str(1-int(original[0]))+original[1:],"临时近邻编号")
        result=compare(dict(labels=report["labels"],weights=matrix,
                            readings=[dict(pred=t["prediction"],score=t["score"]) for t in write["tracks"]]))
        need(all(report.get(k)==v for k,v in result.items()),"换库建议")
        opinion=result["results"][-1]["review"]
        need(opinion and opinion["proposed"]==other and not opinion["retained"] and
             opinion["ratio"]<.25,"近邻示例")
    for i in range(6,len(data),2):
        clone,reupload=data[i:i+2]
        speech=clone["speech"]
        waveout=clone["tracks"][-1]
        need(speech["status"]=="ok" and waveout["sha256"]==reupload["source"]["sha256"] and
             waveout["prediction"]==reupload["tracks"][0]["prediction"] and not reupload["tracks"][0].get("check"),"生成音")
        need(speech["readings"]["clone"]["sha256"]==waveout["sha256"] and
             speech["readings"]["source"]["sha256"]==clone["tracks"][0]["sha256"],"识别输入")
        need(speech["metric"]==("WER" if i==6 else "CER"),"识别口径")
        check_speech(folder,clone,i==8)
        if i==8:
            need(clone["source"]["sha256"]==zh["source"]["sha256"] and
                 "both Mandarin edit distances shown" in meta["checks"],"字形对照")
            for reading in speech["readings"].values():
                need(reading["folded"]["units"]==reading["units"]>0 and
                     reading["folded"]["edits"]>=0 and reading["edits"]>=0,"普通话转写")
    return dict(device=pair["model"]["environment"]["device"],version=meta["version"],requests=len(data),
                checks=len(meta["checks"]),outcomes=[t["outcomes"] for t in pair["tracks"]])

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder",type=Path)
    print(json.dumps(verify(p.parse_args().folder),indent=2))
