"""Exercise the actual loopback HTTP API. The inputs for positive tests are public recordings."""
import argparse,base64,io,json,time,sys,hashlib,urllib.request,urllib.error,urllib.parse,zipfile,concurrent.futures,re
from pathlib import Path
from datetime import datetime,timezone
import soundfile as sf
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
def now():return datetime.now(timezone.utc).isoformat()
def sha(x):return hashlib.sha256(x).hexdigest()
def pack(x,sr,form="WAV",subtype=None):
    f=io.BytesIO()
    sf.write(f,x,sr,format=form,subtype=subtype)
    return f.getvalue()
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("url")
    p.add_argument("out",type=Path)
    p.add_argument("--quick",action="store_true")
    a=p.parse_args()
    assert __debug__ and re.fullmatch(r"http://127\.0\.0\.1:\d+/?",a.url)
    out=a.out
    out.mkdir(parents=True)
    samples=ROOT/"samples"
    raw=(samples/"libri.wav").read_bytes()
    x,sr=sf.read(io.BytesIO(raw),dtype="float32")
    log=[]
    start=now()
    def request(path,data=None,code=200,headers=None,save=False):
        t=time.perf_counter()
        req=urllib.request.Request(a.url.rstrip("/")+path,data,headers={"Content-Type":"audio/wav",**(headers or {})})
        try:
            res=urllib.request.urlopen(req,timeout=180)
        except urllib.error.HTTPError as e:res=e
        with res:
            b=res.read()
            is_json=res.headers.get_content_type()=="application/json"
        obj=json.loads(b) if is_json else b
        entry=dict(path=path,status=res.code,seconds=time.perf_counter()-t,input_sha256=sha(data) if data else None)
        if isinstance(obj,dict):
            if "error" in obj:entry["error"]=obj["error"]
            if "tracks" in obj:
                entry["request"]=obj["id"]
                entry["scores"]=[]
                for v in obj["tracks"]:
                    assert len(v["prediction"])==16 and set(v["prediction"])<={"0","1"}
                    assert abs(np.mean(v["frame_scores"])-v["score"])<1e-6
                    wav=base64.b64decode(v["audio"])
                    assert sha(wav)==v["sha256"]
                    entry["scores"].append({k:v[k] for k in ("kind","prediction","score","sha256")})
                if save:
                    f={**obj,"tracks":[{k:z for k,z in v.items() if k not in ("wave","fft","audio")} for v in obj["tracks"]]}
                    (out/(obj["id"]+".json")).write_text(json.dumps(f,indent=2,ensure_ascii=False),encoding="utf8")
        log.append(entry)
        print(path,res.code,entry.get("error",""),flush=True)
        assert res.code==code,(path,res.code,entry.get("error",""))
        return obj
    cfg=request("/api/health")
    assert cfg["status"]=="ready" and cfg["model"]["learned_missing"]==0
    fixture=request("/api/acceptance.flac")
    assert fixture==(ROOT/"tests/fixtures/fresh.flac").read_bytes() and cfg["acceptance"]["sha256"]==sha(fixture)
    assert cfg["acceptance"]["unknown"] not in cfg["labels"].values()
    if cfg.get("archive"):
        old=request("/api/archive")
        request("/api/archive?row=0",code=404)
        sample=old["spots"][0]
        assert request("/api/archive?row="+sample["observation"])==sample
        assert request("/api/rows?show=archive&limit=1")["total"]==old["differences"]
    request("/api/trace",code=400)
    request("/api/trace?sha256=short",code=400)
    request("/api/trace?sha256=one&sha256=two",code=400)
    request("/api/trace?sha256="+"a"*64+"&other=1",code=400)
    request("/api/trace?sha256="+"g"*64,code=400)
    miss=request("/api/trace?sha256="+sha(fixture[:-1]))
    assert not miss["found"] and not miss["observations"] and miss["verified_bytes"] is None
    trace=request("/api/trace?sha256="+cfg["examples"][1]["sha256"].upper())
    assert trace["found"] and trace["verified_bytes"]==len(raw)
    assert trace["sha256"]==sha(raw) and cfg["examples"][1]["key"] in trace["samples"]
    request("/api/reference",code=400)
    request("/api/reference?id=a&id=b",code=400)
    request("/api/reference?id=missing",code=404)
    request("/api/reference?id=missing&offset=1",code=400)
    follow=request("/api/stats").get("reference")
    if follow:
        uid=next(iter(follow["examples"].values()))
        pair=request("/api/reference?id="+uid)
        assert uid==pair["id"] and [e["kind"] for e in pair["pair"]]==["clean","marked"]
        for entry in pair["pair"]:
            assert entry["id"]==uid and entry["kept_words"]<=entry["original_words"]
            [base]=request("/api/rows?limit=1&start="+str(entry["row"]-1))["rows"]
            assert entry["base_sha256"]==base["sha256"] and entry["prompt_sha256"]==base["prompt"]
            for prefix in ("prompt","prepared","base","aligned"):
                h=entry[prefix+"_sha256"]
                if cfg["audio"] or h in cfg["local_waves"]:
                    assert sha(request("/api/audio/"+h+".wav"))==h
    request("/api/mandarin?limit=1",code=400)
    if cfg["artifacts"]:
        data=request("/api/mandarin")
        assert len(data["rows"]) in (200,800) and data["variants"]
        assert data["table_sha256"]=="6b5a0a799bea2bb22c001f635eaa3fc2904310f0c08addbff275477a80ecf09a"
        assert all(type(r["asr"])==str and type(r["asr_ref"])==str for r in data["rows"])
    request("/api/readings",code=400)
    request("/api/readings?corpus=direct&chain=f5",code=400)
    request("/api/readings?corpus=open&chain=opus",code=404)
    if cfg["artifacts"]:
        evidence=request("/api/readings?corpus=dev&chain=raw")
        assert evidence["codes"]==list(cfg["labels"].values()) and len(evidence["readings"])==2190
        assert all(set(x)=={"row","corpus","id","speaker","kind","source_sha256","sha256","truth","pred","score"} for x in evidence["readings"])
    setting=request("/api/registry")
    assert len(setting["labels"])==100 and setting["settings"]["radius"]==1
    request("/api/registry",b"{}",415)
    mime={"Content-Type":"application/json"}
    request("/api/registry",b"{}",400,mime)
    request("/api/registry",b" "*66000,413,mime)
    request("/api/registry",b'{"labels":[],"labels":[],"readings":[]}',400,mime)
    request("/api/registry",b'{"labels":[{"name":"A","bits":"1000000000000000"}],"readings":[{"pred":"1000000000000000","score":'+b"9"*500+b'}]}',400,mime)
    request("/api/registry",b'{"labels":[{"name":"A","bits":"1000000000000000"}],"readings":[{"pred":"1000000000000000","score":NaN}]}',400,mime)
    for item in cfg["examples"]:
        ref=(samples/(item["key"]+".wav")).read_bytes()
        assert sha(ref)==item["sha256"] and request("/api/audio/"+item["sha256"]+".wav")==ref
        assert cfg["audio"] or item["sha256"] in cfg["local_waves"]
    sample=cfg["examples"][1]
    assert request("/api/audio/"+sample["sha256"]+".wav",code=206,headers={"Range":"bytes=4-27"})==raw[4:28]
    request("/api/audio/nothing.wav",code=404)
    request("/api/health",code=403,headers={"Origin":"https://example.invalid"})
    request("/api/embed",raw,400)
    request("/api/embed?bits=11",raw,400)
    request("/api/detect",b"not sound",400)
    request("/api/detect",b"",400)
    request("/api/detect",pack(np.zeros(16000),sr),400)
    request("/api/detect",pack(x[:7999],sr),400)
    request("/api/detect",pack(np.tile(x,9),sr),400)
    request("/api/detect",pack(np.full(sr,np.nan),sr,"WAV","FLOAT"),400)
    request("/api/edit?effect=nonexistent",raw,400)
    request("/api/clone?bits=0000000000000000",raw,400)
    request("/api/clone?bits=0000000000000000&case_mode=other",raw,400)
    request("/api/clone?bits=0000000000000000&audit=other",raw,400)
    request("/api/detect?case_mode=auto",raw,400)
    request("/api/detect?levels=00000000",raw,400)
    for suffix in ("","&levels=0000000","&levels=100000001","&levels=01000a00","&levels=11111111&effect=identity"):
        request("/api/layers?bits=0101010100000000"+suffix,raw,400)
    request("/api/jobs/wrong",code=404)
    request("/api/detect?bits=0&bits=1",raw,400)
    # The client should receive the complete JSON error even while the WAV is still uploading.
    longer=pack(np.tile(x,6),sr)
    for _ in range(3):
        assert request("/api/detect?bits=0&bits=1",longer,400)["error"]
        assert request("/api/detect",longer,403,{"Origin":"https://example.invalid"})["error"]
        assert request("/api/unknown",longer,404)["error"]
        assert request("/api/registry",longer,415)["error"]
    for metadata in [("/api/health","ready")]:
        assert request(metadata[0])["status"]==metadata[1]
    wav=request("/api/embed?bits=0101010100000000",raw,save=True)
    assert wav["source"]["sha256"]==sha(raw)
    protected=base64.b64decode(wav["tracks"][1]["audio"])
    assert sha(protected)!=sha(raw)
    layers=request("/api/layers?bits=0101010100000000&levels=01111111",raw)
    assert layers["action"]=="layers" and layers["write_indices"]==[10,10,0,0]
    assert len(layers["intervention"]["layers"])==8
    assert all("check" not in t for t in layers["tracks"][:2])
    assert all(t["sha256"]==sha(protected) and t["rvq_indices"]==list(range(1,8)) for t in layers["tracks"][2:])
    assert layers["intervention"]["reference"]["standard_sha256"]==sha(protected)
    none=request("/api/layers?bits=0101010100000000&levels=00000000",pack(x[:12001],sr))
    assert len(none["tracks"])==4 and all(t["samples"]==12001 for t in none["tracks"])
    assert none["tracks"][1]["sha256"]==none["tracks"][3]["sha256"] and "check" not in none["tracks"][3]
    v=request("/api/detect",protected,save=True)["tracks"][0]
    obs=[dict(pred=v["prediction"],score=v["score"])]
    def compare(labels,valid=200):
        return request("/api/registry",json.dumps(dict(labels=labels,readings=obs)).encode("utf8"),valid,mime)
    again=compare([{"name":k,"bits":b} for k,b in cfg["labels"].items()])
    assert again["results"][0]["votes"]["adaptive"]==v["improved"]["bits"] and again["settings"]["radius"]==2
    assert compare(setting["labels"])["results"][0]["pred"]==v["prediction"]
    matrix=[z["values"] for z in v["symbols"]]
    data=dict(labels=[dict(name="match",bits=v["prediction"])],readings=obs)
    def detailed(weights,status=200):
        return request("/api/registry",json.dumps(dict(data,weights=weights)).encode("utf8"),status,mime)
    response=detailed([matrix])["results"][0]
    if v["gate"]:assert response["review"]["retained"] and response["review"]["ratio"]==1
    else:assert response["review"] is None
    for bad in ([matrix[:3]],None,[],[[False]*4],[[[0]*16]*4]):detailed(bad,400)
    compare(setting["labels"][:1]*2,400)
    compare(setting["labels"]*2,400)
    assert "check" not in v and v["prediction"]==wav["tracks"][1]["prediction"]
    mono=request("/api/detect",raw)["tracks"][0]
    stereo=request("/api/detect",pack(np.column_stack([x,-x]),sr))
    assert stereo["source"]["channels"]==2 and stereo["tracks"][0]["sha256"]==mono["sha256"]
    if not a.quick:
        from scipy.signal import resample_poly
        for rate in (8000,16001,22050,44100,48000):
            sig=resample_poly(x,rate,sr)
            got=request("/api/detect",pack(sig,rate))
            assert got["source"]["sample_rate"]==rate and got["tracks"][0]["sample_rate"]==16000
        for fmt in ["FLAC","MP3","OGG","AIFF"]:
            other=request("/api/detect",pack(x,sr,fmt))
            assert other["source"]["format"]==fmt
        for k in cfg["effects"]:
            if k=="identity":continue
            u=request("/api/edit?bits=0101010100000000&effect="+k,protected)
            assert u["tracks"][0]["sha256"]==sha(protected)
            assert u["tracks"][1]["sha256"]!=sha(protected)
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            z=list(pool.map(lambda wav:request("/api/detect",wav),[raw,protected]))
        assert [e["source"]["sha256"] for e in z]==[sha(raw),sha(protected)]
    summary=dict(start=start,end=now(),mode="quick" if a.quick else "full",actual=cfg["model"]["environment"],results=log)
    (out/"checks.json").write_text(json.dumps(summary,indent=2,ensure_ascii=False),encoding="utf8")
    print("OK",len(log),flush=True)
if __name__=="__main__":main()
