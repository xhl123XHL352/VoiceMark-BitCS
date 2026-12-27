"""Run the live CLI on bundled public speech. Reopen each output in a fresh, blind process."""
from pathlib import Path
import argparse,datetime as dt,hashlib,json,sys,subprocess,wave
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"core")]
from studio.decision import LABELS

def read(file):return json.loads(file.read_text(encoding="utf8"))
def digest(file):return hashlib.sha256(file.read_bytes()).hexdigest()
def stamp():return dt.datetime.now(dt.timezone.utc).isoformat(timespec="milliseconds")
def need(test,label):
    if not test:raise ValueError("现场克隆凭证不一致，"+label)

def plan():
    samples={v["key"]:v for v in read(ROOT/"samples/index.json")}
    for name,source,mode,lang in (("upper","libri","verbatim","en"),("sentence","libri","auto","en"),
                                    ("mandarin","mandarin","auto","zh")):
        item=samples[source]
        target=item["target"].upper().rstrip(".") if lang=="en" else item["target"]
        yield name,dict(file="samples/"+source+".wav",ref=item["ref"],target=target,language=lang,
                        sha256=item["sha256"],bits=LABELS["VoiceMark"],case_mode=mode)

def arguments(s,device):
    return [["clone",s["file"],"--bits",s["bits"],"--ref",s["ref"],"--target",s["target"],
             "--case-mode",s["case_mode"],"--audit","auto","--device",device,"--out","{CASE}/write"],
            ["detect","{CASE}/write/clone.wav","--device",device,"--out","{CASE}/blind"]]

def run(folder,device):
    folder.mkdir(parents=True)
    logs=[]
    for name,config in plan():
        here=folder/name
        here.mkdir()
        for args in arguments(config,device):
            value=[a.replace("{CASE}",str(here)) for a in args]
            start=stamp()
            print(start,name,args[0],device,flush=True)
            res=subprocess.run([sys.executable,"-B","-X","utf8","run.py",*value],cwd=ROOT)
            if res.returncode:raise SystemExit(res.returncode)
            out=here/("write" if args[0]=="clone" else "blind")
            logs.append(dict(name=name,device=device,command=args,started=start,ended=stamp(),
                        receipt=digest(out/"receipt.json")))
    with (folder/"runs.json").open("x",encoding="utf8") as f:
        json.dump(logs,f,ensure_ascii=False,indent=2)
        f.write("\n")

def verify(folder):
    from lab.verify import content_edits
    logs=iter(read(folder/"runs.json"))
    ids=set();matched=set();checks={}
    for name,s in plan():
        here=folder/name
        need(digest(ROOT/s["file"])==s["sha256"],name)
        messages=[]
        for index,part in enumerate(("write","blind")):
            base=here/part
            p=base/"receipt.json"
            log=next(logs)
            device=log["device"]
            need(device in ("cpu","cuda") and log["name"]==name and log["command"]==arguments(s,device)[index],name)
            need(digest(p)==log["receipt"] and log["started"]<=log["ended"],name)
            data=read(p)
            need(data["model"]["environment"]["device"]==device and data["id"] not in ids,name)
            need(data["action"]==("clone" if index==0 else "detect") and data["elapsed"]>0,name)
            ids.add(data["id"])
            for v in data["tracks"]:
                wavpath=base/(v["kind"]+".wav")
                need(digest(wavpath)==v["sha256"],name)
                with wave.open(str(wavpath),"rb") as wf:
                    need(wf.getnframes()==v["samples"] and wf.getframerate()==16000 and
                         wf.getnchannels()==1 and wf.getsampwidth()==2,name)
                need(0<=v["score"]<=1 and v["gate"]==(v["score"]>=.01),name)
                need(abs(sum(v["frame_scores"])/len(v["frame_scores"])-v["score"])<1e-5,name)
                need(len(v["prediction"])==16 and not set(v["prediction"])-set("01"),name)
            messages.append(data)
        original,blind=messages
        source,marked,clip=original["tracks"]
        tested,=blind["tracks"]
        need(original["payload"]==s["bits"] and original["source"]["sha256"]==s["sha256"] and
             original["source"]["pcm_sha256"]==source["sha256"],name)
        need(blind["source"]["sha256"]==clip["sha256"] and not tested.get("check") and
             tested["sha256"]==clip["sha256"],name)
        c=original["clone"]
        need(c["reference_sha256"]==marked["sha256"] and c["published_16k_sha256"]==clip["sha256"] and
             c["seed"]==2025 and c["case_mode"]==s["case_mode"],name)
        if s["language"]=="en":matched.add(marked["sha256"])
        speech=original["speech"]
        zh=s["language"]=="zh"
        need(speech["status"]=="ok" and speech["metric"]==("CER" if zh else "WER") and
             speech["model"]["language"]==s["language"] and -1.00001<=speech["cosine"]<=1.00001,name)
        for file,h in speech["code"].items():need(digest(ROOT/file)==h,file)
        for track,key in ((source,"ref"),(clip,"target")):
            ref=s[key]
            used=ref.capitalize()+"." if name=="sentence" else ref
            need(hashlib.sha256(ref.encode("utf8")).hexdigest()==c["original_text_sha256"][key],name)
            need(hashlib.sha256(used.encode("utf8")).hexdigest()==c[key+"_sha256"],name)
            r=speech["readings"][track["kind"]]
            need(r["sha256"]==track["sha256"] and r["samples"]==track["samples"] and
                 content_edits(used,r["transcript"],zh)==(r["units"],r["recognized"],r["edits"]),name)
            if zh:
                src=ROOT/"third_party/OpenCC/TSCharacters.txt"
                table={t.split("\t")[0]:t.split("\t")[1].split()[0] for t in src.read_text(encoding="utf8").splitlines()}
                def fold(x):return "".join(table.get(ch,ch) for ch in x)
                folded=r["folded"]
                need(fold(r["transcript"])==folded["transcript"] and
                     content_edits(fold(used),folded["transcript"],True)==
                     (folded["units"],folded["recognized"],folded["edits"]),name)
            else:need("folded" not in r,name)
        need(c["formatted"]==(["ref","target"] if name=="sentence" else []),name)
        out=speech["readings"]["clone"]
        checks[name]=dict(prediction=clip["prediction"],blind=tested["prediction"],
                         same=clip["prediction"]==tested["prediction"],metric=speech["metric"],
                         edits=out["edits"],units=out["units"],transcript=out["transcript"],cosine=speech["cosine"])
        if zh:checks[name]["folded"]=out["folded"]
    need(len(matched)==1 and len(ids)==6 and next(logs,None) is None,"测试范围")
    return checks

def main():
    if not __debug__:raise SystemExit("Please use a standard Python interpreter.")
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("step",choices=["run","verify"])
    p.add_argument("--device",choices=["cpu","cuda"],default="cpu")
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    folder=a.out.resolve()
    if a.step=="run":run(folder,a.device)
    print(json.dumps(verify(folder),ensure_ascii=False,indent=2))

if __name__=="__main__":main()
