"""Check the browser capture test with the Python standard library only."""
import argparse,array,json,math,sys,wave
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from studio.decision import evaluate
from client.verify_browser import read,digest,need

def samples(p,hz=16000):
    with wave.open(str(p),"rb") as f:
        need(f.getframerate()==hz and f.getsampwidth()==2 and f.getnchannels()==1,p.name)
        audio=array.array("h",f.readframes(f.getnframes()))
        if sys.byteorder!="little":audio.byteswap()
    return audio

def similarity(x,y):
    # Estimate a small delay from a sparse subset, then use all samples with zero padding.
    # Browser capture includes Opus encoding, resampling and a variable start offset.
    mid=range(2400,min(len(x),len(y))-2400,131)
    def dot(lag):return sum(x[k]*y[k+lag] for k in mid)
    start=max(range(-2400,2401),key=dot)
    def score(lag):return sum(x[k]*y[k+lag] for k in range(max(0,-lag),min(len(x),len(y)-lag)))
    xy,lag=max((score(i),i) for i in range(start-4,start+5))
    norm=math.sqrt(sum(v*v for v in x)*sum(v*v for v in y))
    return lag,xy/norm if norm else 0

def verify(home):
    index=read(home/"capture.json")
    need(index["physical_microphone"] is False and index["device"]=="Chromium file-backed capture","采集方式")
    need(index["channel"] in ("chrome","msedge") and index["version"] and index["start"]<index["end"],"浏览器")
    need(len(index["checks"])==8 and index["requests"]==["/api/embed","/api/detect"],"测试次序")
    fixture=ROOT/"samples/libri.wav"
    need(index["source"]=="samples/libri.wav" and digest(fixture)==index["sha256"],"公开输入样例")
    a=read(home/"embed.json");b=read(home/"blind.json")
    need(a["action"]=="embed" and b["action"]=="detect" and a["id"]!=b["id"],"写入再独立读取")
    raw,marked=a["tracks"]
    other,=b["tracks"]
    captured=a["source"]
    need(digest(home/"capture.wav")==captured["sha256"]!=index["sha256"] and
         captured["frames"]==len(samples(home/"capture.wav",captured["sample_rate"])) and
         captured["channels"]==1 and captured["duration"]==captured["frames"]/captured["sample_rate"],"采集文件")
    need(digest(home/"source.wav")==captured["pcm_sha256"]==raw["sha256"],"重采样")
    need(digest(home/"marked.wav")==marked["sha256"]==b["source"]["sha256"]==other["sha256"],"独立输入")
    need(marked["check"]["expected"]==a["payload"] and not other.get("check"),"盲检请求")
    for item in (a,b):
        need(item["elapsed"]>0 and item["model"]["weights"]==a["model"]["weights"],"本机模型")
        for v in item["tracks"]:
            frames=v["frame_scores"]
            need(frames and abs(sum(frames)/len(frames)-v["score"])<1e-5,"检测均值")
            value=evaluate(v["score"],v["prediction"],v.get("check",{}).get("expected"))
            need(all(v[k]==s for k,s in value.items()),"归属结果")
    source=samples(home/"source.wav")
    need(raw["samples"]==len(source) and marked["samples"]==len(samples(home/"marked.wav")),"音轨长度")
    lag,align=similarity(samples(fixture),source)
    need(align>.75,"测试设备录音与输入样例的时移相关过低")
    need(marked["prediction"]==other["prediction"],"两次读取结果不一致")
    return dict(channel=index["channel"],browser=index["version"],physical_microphone=False,
                capture_seconds=captured["duration"],delay_samples=lag,waveform_cosine=align,
                bits=other["prediction"],correct=marked["check"]["correct_bits"],score=other["score"],
                device=a["model"]["environment"]["device"])

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder",type=Path)
    print(json.dumps(verify(p.parse_args().folder),indent=2))
