"""Take archived prompt WAVs as audio inputs. Create new, auditable observations for each."""
from pathlib import Path
import argparse,sys,shutil,time,torch
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"core")]
from lab.trial import read,now,sha
from studio.environment import ASSETS,actual
from vmkit.common import code_fingerprint,read_jsonl,write_jsonl,dump
from vmkit.model import VoiceMark,load_audio
from tools.extract_prompt_inputs import TARGET,DEMO,PACKAGE

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--primary",type=Path,required=True)
    ap.add_argument("--out",type=Path,required=True)
    a=ap.parse_args()
    home=a.out.resolve();primary=a.primary.resolve()
    if not __debug__ or any((p/"FROZEN.json").is_file() for p in (home,*home.parents)):ap.error("Invalid location or Python -O")
    claim=read(TARGET/"index.json")
    assert claim["demo_sha256"]==DEMO and claim["archive_sha256"]==PACKAGE and len(claim["files"])==8
    assert sha(primary/"results.jsonl")==read(primary/"completion.json")["results_sha256"]
    ref=read(primary/"protocol.json")
    assert sha(primary/"protocol.json")==read(primary/"completion.json")["protocol_sha256"]
    inputs={v["id"]:v for v in read_jsonl(primary/"results.jsonl") if v["condition"]=="original"}
    data=ref["manifest"][:8]
    vm=VoiceMark(ASSETS,"cpu",4)
    protocol=dict(seed=ref["seed"],manifest=data,source="demo prompt input only",index=sha(TARGET/"index.json"),
                  parent=sha(primary/"results.jsonl"),implementation=code_fingerprint(),script=sha(Path(__file__)),
                  environment=actual("cpu"),model_revision=vm.lock["revision"])
    if (home/"protocol.json").is_file():assert read(home/"protocol.json")==protocol
    else:dump(home/"protocol.json",protocol)
    rows=[]
    for item,legacy in zip(data,claim["files"]):
        uid=item["id"]
        assert uid==legacy["id"] and legacy["file"]==uid+".wav"
        clean=inputs[uid]
        bank=primary/"candidates"/(uid+".json")
        dest=home/"candidates"/bank.name
        dest.parent.mkdir(exist_ok=True,parents=True)
        if not dest.exists():shutil.copyfile(bank,dest)
        assert sha(dest)==sha(bank)
        for method,source,h in (("original",primary/clean["audio"],clean["audio_sha256"]),
                           ("wm_identity",TARGET/legacy["file"],legacy["sha256"])):
            assert sha(source)==h
            p=home/"audio"/uid/(method+".wav")
            p.parent.mkdir(exist_ok=True,parents=True)
            if not p.exists():shutil.copyfile(source,p)
            assert sha(p)==h
            path=home/"rows"/(uid+"_"+method+".json")
            if not path.exists():
                start=now()
                t=time.perf_counter()
                score,pred=vm.decode(load_audio(p,60))
                dump(path,dict(id=uid,condition=method,source="primary clean" if method=="original" else "archived input WAV",
                       audio=p.relative_to(home).as_posix(),audio_sha256=h,prediction=pred,presence_score=score,started=start,
                       seconds=time.perf_counter()-t))
            row=read(path);assert row["audio_sha256"]==h
            rows.append(row)
            print(uid,method,row["prediction"],flush=True)
    results=home/"results.jsonl"
    if results.is_file():assert read_jsonl(results)==rows
    else:write_jsonl(results,rows)
    lock=dict(complete=True,samples=len(data),rows=len(rows),results_sha256=sha(results),protocol_sha256=sha(home/"protocol.json"))
    if (home/"completion.json").exists():assert read(home/"completion.json")==lock
    else:dump(home/"completion.json",lock)
if __name__=="__main__":main()
