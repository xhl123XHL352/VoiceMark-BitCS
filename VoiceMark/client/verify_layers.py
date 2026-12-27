"""Offline validation of downloaded RVQ comparison records, using the standard library."""
from pathlib import Path
import argparse,json,sys,math,wave,array
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from client.check import DEFAULT,sha,read,require
from studio.decision import evaluate,validate_bits

def samples(path,track):
    require(sha(path.read_bytes())==track["sha256"],path.name)
    with wave.open(str(path),"rb") as wav:
        n=wav.getnframes()
        require((wav.getnchannels(),wav.getsampwidth(),wav.getframerate(),n)==(1,2,16000,track["samples"]),path.name)
        data=array.array("h",wav.readframes(n))
    if sys.byteorder=="big":data.byteswap()
    require(len(data)==n,path.name)
    return data

def si_snr(a,b):
    n=min(len(a),len(b))
    mean_x=sum(a[:n])/n
    mean_y=sum(b[:n])/n
    x=[(v-mean_x)/32768 for v in a[:n]]
    y=[(v-mean_y)/32768 for v in b[:n]]
    scale=math.fsum(u*v for u,v in zip(x,y))/math.fsum(u*u for u in x)
    target=math.fsum((scale*u)**2 for u in x)
    noise=math.fsum((v-scale*u)**2 for u,v in zip(x,y))
    return 10*math.log10((target+1e-12)/(noise+1e-12))

def check_trace(row):
    obj=row["intervention"]
    require(obj["code_sha256"]==sha((ROOT/"studio/layers.py").read_bytes()) and obj["scope"]=="inference_only","执行代码")
    require(len(obj["layers"])==8 and len(obj["shape"])==3 and obj["shape"][:2]==[1,1024],"量化器形状")
    for i,values in enumerate(obj["layers"]):
        require(values["layer"]==i+1 and values["rvq_index"]==i and
                values["kind"]==("acoustic" if i else "semantic"),"层号")
        for stem in ("input","update"):
            frames=values[stem+"_by_frame"]
            require(len(frames)==obj["shape"][2]>0 and all(0<=x<math.inf for x in frames),"帧数")
            rms=math.sqrt(math.fsum(x*x for x in frames)/len(frames))
            require(math.isclose(rms,values[stem+"_rms"],rel_tol=1e-11),"逐帧 RMS")
    standard=row["tracks"][2]
    ref=obj["reference"]
    require(ref["standard_sha256"]==standard["sha256"] and ref["same_wav"]==(ref["author_sha256"]==standard["sha256"])
            and ref["same_prediction"]==(ref["author_prediction"]==standard["prediction"])
            and ref["score_delta"]==abs(standard["score"]-ref["author_score"]),"作者路径核对")
    require(ref["compared_samples"]==min(standard["samples"],ref["author_samples"])>0
            and 0<=ref["max_abs_delta"]<math.inf and 0<=ref["author_score"]<=1,"波形比较范围")
    return {k:ref[k] for k in ("same_wav","same_prediction","score_delta","max_abs_delta")}

def check_scores(tr,tag):
    frames=tr["frame_scores"]
    require(frames and all(0<=s<=1 for s in frames) and abs(sum(frames)/len(frames)-tr["score"])<1e-5,tag)
    compare=evaluate(tr["score"],validate_bits(tr["prediction"]),tr.get("check",{}).get("expected"))
    require(all(tr[k]==v for k,v in compare.items()),tag)

def check_clips(r,paths,mask):
    bits=validate_bits(r["payload"])
    require(r["write_indices"]==[int(bits[i:i+4][::-1],2) for i in range(0,16,4)],"写入下标")
    require(len(mask)==8 and not set(mask)-set("01"),"层开关")
    indices=[j for j,b in enumerate(mask) if b=="1"]
    require(r["intervention"]["mask"]==mask and len(r["tracks"])==4,"层选择")
    working=None
    for j,(tr,kind,which) in enumerate(zip(r["tracks"],("source","reconstructed","marked","selected"),
                                          (None,[],list(range(1,8)),indices))):
        require(tr["kind"]==kind and tr.get("rvq_indices")==which and
                tr.get("check",{}).get("expected")== (r["payload"] if which else None)
                and ("check" in tr)==bool(which),kind)
        data=samples(paths[kind],tr)
        if not j:
            working=data
            require(tr["sha256"]==r["source"]["pcm_sha256"],kind)
        else:
            q=tr["quality"]
            require(q["aligned_samples"]==min(len(working),len(data)) and
                    abs(q["si_snr_db"]-si_snr(working,data))<1e-6,"SI-SNR "+kind)
    return dict(check_trace(r),frames=r["intervention"]["shape"][-1],
                standard=r["tracks"][2]["check"]["correct_bits"],
                selected=r["tracks"][3].get("check",{}).get("correct_bits"))

def verify_cli(folder,source,blind=None):
    r=read(folder/"receipt.json")
    require(r["action"]=="layers" and r["elapsed"]>0,"分层命令")
    require(sha(source.read_bytes())==r["source"]["sha256"],"输入录音")
    for tr in r["tracks"]:check_scores(tr,tr["kind"])
    paths={k:folder/(k+".wav") for k in ("source","reconstructed","marked","selected")}
    mask=r["intervention"]["mask"]
    result=dict(mask=mask,**check_clips(r,paths,mask))
    if blind is not None:
        raw=read(blind/"receipt.json")
        require(raw["action"]=="detect" and raw["id"]!=r["id"] and "payload" not in raw and raw["elapsed"]>0,"检测命令")
        current,=raw["tracks"]
        last=r["tracks"][-1]
        require(current["kind"]=="tested" and "check" not in current and
                raw["source"]["sha256"]==last["sha256"]==current["sha256"]==raw["source"]["pcm_sha256"],"盲读输入")
        check_scores(current,"盲读输出")
        samples(blind/"tested.wav",current)
        result["blind"]=dict(prediction=current["prediction"],same_prediction=current["prediction"]==last["prediction"],
                             score_delta=abs(current["score"]-last["score"]))
    return result

def verify(folder):
    index=read(folder/"browser.json")
    require(index["channel"] in ("chrome","msedge") and index["version"] and index["start"]<index["completed"],"浏览器")
    actions=index["actions"]
    require([r["prefix"] for r in actions]==["early3","semantic","blind"] and len({r["id"] for r in actions})==3,"测试范围")
    outcome={}
    prev=None
    for i,step in enumerate(actions):
        tag=step["prefix"]
        r=read(folder/(tag+".json"))
        require(r["id"]==step["id"] and r["action"]==step["action"]==("layers" if i<2 else "detect")
                and r["elapsed"]>0 and r["source"]["sha256"]==step["hash"],tag)
        for tr in r["tracks"]:check_scores(tr,tag)
        if tag=="blind":
            tr,=r["tracks"]
            require(tr["sha256"]==step["hash"]==prev["sha256"] and "check" not in tr,"独立复检")
            outcome[tag]=dict(same_prediction=tr["prediction"]==prev["prediction"],prediction=tr["prediction"])
            continue
        require(step["hash"]==sha(DEFAULT.read_bytes()) and r["payload"]=="1000010001011100" and
                r["write_indices"]==[1,2,10,3],"输入与写入序号")
        mask=("01110000","10000000")[i]
        paths={k:folder/(("early3" if k!="selected" else tag)+"-"+k+".wav")
               for k in ("source","reconstructed","marked","selected")}
        outcome[tag]=check_clips(r,paths,mask)
        prev=r["tracks"][3]
    return outcome

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder",type=Path)
    p.add_argument("--input",type=Path,help="核对 run.py layers 生成的目录时，指定推理所用的原始录音")
    p.add_argument("--blind",type=Path,help="可选，用 run.py detect 仅读取 selected.wav 所得的目录")
    args=p.parse_args()
    if args.blind and not args.input:p.error("--blind 需要提供 --input")
    result=verify_cli(args.folder,args.input,args.blind) if args.input else verify(args.folder)
    print(json.dumps(result,indent=2))
