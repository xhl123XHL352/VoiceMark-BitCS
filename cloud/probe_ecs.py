"""Check the two localhost services, re-upload real WAV bytes and compare attribution."""
from pathlib import Path
import base64,datetime,hashlib,json,platform,socket,sys,urllib.request,urllib.error
if not __debug__:raise SystemExit("Do not use -O")
open_url=urllib.request.build_opener(urllib.request.ProxyHandler({})).open
def req(port,path,raw=None,code=200):
    url="http://127.0.0.1:"+str(port)
    r=urllib.request.Request(url+path,raw,{"Origin":url,"Content-Type":"application/octet-stream"})
    try:
        with open_url(r,timeout=240) as p:status=p.status;b=p.read()
    except urllib.error.HTTPError as e:status=e.code;b=e.read()
    assert status==code,(path,status,b[:150])
    return b
def app(path,raw=None,code=200):return json.loads(req(17863,path,raw,code))
def sha(v):return hashlib.sha256(v).hexdigest()
def main():
    print("VoiceMark A021 |",socket.gethostname(),datetime.datetime.now().astimezone().isoformat(timespec="seconds"))
    health=app("/api/health")
    assert health["status"]=="ready" and health["compact"]==845
    print("Python",platform.python_version(),"| Torch",health["model"]["environment"]["torch"],"| CPU |",health["compact"],"WAV")
    assert b"<html" in req(17863,"/").lower()
    assert json.loads(req(17862,"/health"))["status"]=="ok"
    source=req(17863,"/api/acceptance.flac")
    assert sha(source)==health["acceptance"]["sha256"]
    known="1000010101010011"
    unknown="0010100011001111"
    written=app("/api/embed?bits="+unknown,source)["tracks"][-1]
    wav=base64.b64decode(written["audio"])
    assert wav.startswith(b"RIFF") and sha(wav)==written["sha256"]
    reloaded=app("/api/detect",wav)["tracks"][0]
    assert written["prediction"]==reloaded["prediction"]==unknown
    assert "check" not in reloaded and reloaded["gate"] and reloaded["sha256"]==sha(wav)
    print("Workbench embed + blind detect",reloaded["prediction"],"16/16",format(reloaded["score"],".4f"))
    print("Exported WAV SHA256",sha(wav))
    pair=app("/api/pair?bits="+known+"&unknown="+unknown,source)["tracks"]
    assert [q["condition"] for q in pair]==["clean","unknown","registered"]
    assert pair[1]["sha256"]==sha(wav) and pair[1]["prediction"]==unknown and pair[2]["prediction"]==known
    assert [q["improved"]["name"] for q in pair]==[None,None,"VoiceMark"]
    assert pair[1]["demo"]["name"]=="World Peace"
    for q in pair:
        print(q["condition"].ljust(11),format(q["score"],".4f"),"|",q["demo"]["name"] or "reject","->",q["improved"]["name"] or "reject")
    app("/api/embed?bits=011",source,400)
    print("Invalid ID: HTTP 400")
    print("A021_CLOUD_WORKBENCH_PASS")
if __name__=="__main__":main()
