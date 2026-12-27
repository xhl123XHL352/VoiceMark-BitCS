"""Reproducible loopback acceptance test; standard library only.

Run .../check.py run --port 7860 --out runs/example --input your.wav --bits 0010100011001111
or  .../check.py verify runs/example --input your.wav
The blind read sends only the exported WAV. No previous request id or bits are sent.
"""
from pathlib import Path
import argparse,datetime as dt,http.client,base64,io,hashlib,json,math,sys,wave,re
ROOT=Path(__file__).resolve().parents[1]
DEFAULT=ROOT/"tests/fixtures/fresh.flac"
BITS="0010100011001111"

def require(ok,source):
    if not ok:raise ValueError("核对失败，"+str(source))

def sha(blob):return hashlib.sha256(blob).hexdigest()
def read(p):return json.loads(p.read_text(encoding="utf-8-sig"))
def save(p,obj):
    with p.open("x",encoding="utf8",newline="\n") as f:
        print(json.dumps(obj,ensure_ascii=False,allow_nan=False,indent=2),file=f)
def stamp():return dt.datetime.now(dt.timezone.utc).isoformat(timespec="milliseconds")

def run(folder,source,bits,port):
    require(re.fullmatch("[01]{16}",bits),"需提供 16 位 0/1")
    require(1<=port<=65535,"端口错误")
    require(0<source.stat().st_size<=24*1024*1024,"输入大小")
    folder.mkdir(parents=True,exist_ok=False)
    raw=source.read_bytes()
    events=[]
    store={}
    def request(name,path,audio,code=200):
        # Request audio is raw bytes, not a local path. Use separate TCP connections.
        conn=http.client.HTTPConnection("127.0.0.1",port,timeout=300)
        start=stamp()
        try:
            conn.request("POST",path,audio,{"Content-Type":"application/octet-stream"})
            response=conn.getresponse();blob=response.read();payload=json.loads(blob)
            require(response.status==code,(path,response.status,payload.get("error")))
        finally:conn.close()
        for track in payload.get("tracks",[]):
            b=base64.b64decode(track.pop("audio"),validate=True)
            require(sha(b)==track["sha256"],name)
            track.pop("wave",None);track.pop("fft",None)
            h=track["sha256"]
            if h not in store:
                store[h]=name+"-"+track["kind"]+".wav"
                with (folder/store[h]).open("xb") as f:f.write(b)
        path_out=folder/(name+".json")
        save(path_out,payload)
        events.append(dict(name=name,path=path,method="POST",sent=start,received=stamp(),status=response.status,
                       request_sha256=sha(audio),response_bytes=len(blob),receipt_sha256=sha(path_out.read_bytes())))
        return payload
    result=request("write","/api/embed?bits="+bits,raw)
    marked=folder/store[result["tracks"][1]["sha256"]]
    request("blind","/api/detect",marked.read_bytes())
    request("clean","/api/detect",raw)
    request("invalid","/api/embed?bits=101",raw,400)
    save(folder/"index.json",dict(start=events[0]["sent"],host="127.0.0.1",port=port,
                             files=store,requests=events,input_sha256=sha(raw),client_sha256=sha(Path(__file__).read_bytes())))
    return verify(folder,source)

def verify(folder,source=DEFAULT):
    index=read(folder/"index.json")
    initial=sha(source.read_bytes())
    require(index["host"]=="127.0.0.1" and index["input_sha256"]==initial,"输入文件")
    require(index["client_sha256"]==sha(Path(__file__).read_bytes()),"客户端版本")
    events=index["requests"]
    require([q["name"] for q in events]==["write","blind","clean","invalid"],"请求顺序")
    store=index["files"];payloads=[];seen=set()
    for entry in events:
        name=entry["name"]
        f=folder/(name+".json")
        require(entry["method"]=="POST" and sha(f.read_bytes())==entry["receipt_sha256"],name)
        payload=read(f)
        if name=="invalid":
            require(entry["status"]==400 and entry["request_sha256"]==initial and
                    entry["path"]=="/api/embed?bits=101" and payload.get("error"),"异常请求")
            continue
        require(entry["status"]==200 and payload["source"]["sha256"]==entry["request_sha256"],name)
        require(not payload["model"]["learned_missing"] and not payload["model"]["unexpected"],"权重映射")
        require(payload["action"]==("embed" if name=="write" else "detect"),name)
        for track in payload["tracks"]:
            h=track["sha256"];base=store[h]
            require(re.fullmatch("[a-z0-9_-]+[.]wav",base) and (folder/base).resolve().is_relative_to(folder.resolve()),base)
            wav=(folder/base).read_bytes()
            require(sha(wav)==h,base);seen.add(h)
            with wave.open(io.BytesIO(wav)) as wf:
                require(wf.getnframes()==track["samples"] and wf.getnchannels()==1 and wf.getframerate()==16000 and wf.getsampwidth()==2,base)
            values=track["frame_scores"]
            require(values and all(0<=x<=1 for x in values) and abs(sum(values)/len(values)-track["score"])<2e-6,"逐帧均值")
            require(track["gate"]==(track["score"]>=track["threshold"]) and track["threshold"]==.01,"模型门槛")
            bits=track["prediction"]
            require(re.fullmatch("[01]{16}",bits) and len(track["symbols"])==4,"候选位串")
            for i,k in enumerate(track["symbols"]):
                a=k["values"]
                require(len(a)==16 and all(0<=x<=1 for x in a) and abs(sum(a)-1)<1e-5,"分类头")
                require(a.index(max(a))==k["decoded"]==int(bits[4*i:4*i+4][::-1],2),"低位优先")
        payloads.append(payload)
    require(set(store)==seen,"多余或缺失的文件")
    w,b,c=payloads
    raw,marked=w["tracks"]
    require([e["path"] for e in events[:3]]==["/api/embed?bits="+w["payload"],"/api/detect","/api/detect"],"请求参数")
    require(w["source"]["sha256"]==c["source"]["sha256"]==initial,"两次原始输入")
    require(len(set(v["id"] for v in payloads))==3,"独立请求编号")
    require(all(x["model"]==w["model"] and len(x["tracks"])==1 and "payload" not in x and "check" not in x["tracks"][0]
              for x in (b,c)),"检测请求必须独立于写入编号")
    tested=b["tracks"][0];clean=c["tracks"][0]
    require(marked["sha256"]==b["source"]["sha256"]==tested["sha256"]!=raw["sha256"],"写入、另存 WAV 与重新上传")
    require(raw["sha256"]==clean["sha256"] and raw["prediction"]==clean["prediction"],"原音读回")
    require(marked["prediction"]==tested["prediction"] and marked["gate"]==tested["gate"],"水印读回")
    details=dict(device=w["model"]["environment"]["device"],input_sha256=initial,marked_sha256=marked["sha256"],
             expected=w["payload"],read=tested["prediction"],score=tested["score"],unmarked_score=clean["score"],
             exact=w["payload"]==tested["prediction"],over_threshold=tested["gate"],invalid_status=events[-1]["status"])
    require(marked["check"]["expected"]==w["payload"] and marked["check"]["exact"]==details["exact"],"写入核对")
    print(json.dumps(details,ensure_ascii=False,indent=2))
    return details

if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    sub=ap.add_subparsers(dest="mode",required=True)
    p=sub.add_parser("run")
    p.add_argument("--port",type=int,default=7860)
    p.add_argument("--out",required=True,type=Path)
    p.add_argument("--bits",default=BITS)
    q=sub.add_parser("verify")
    q.add_argument("folder",type=Path)
    for op in p,q:
        op.add_argument("--input",type=Path,default=DEFAULT)
        op.add_argument("--require-exact",action="store_true")
    a=ap.parse_args()
    try:
        result=run(a.out,a.input,a.bits,a.port) if a.mode=="run" else verify(a.folder,a.input)
        if a.require_exact:require(result["exact"] and result["over_threshold"],"未整串读对或分数低于门槛")
    except (ValueError,OSError,KeyError) as ex:raise SystemExit(str(ex))
