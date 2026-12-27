"""Inference-only intervention on RVQ levels. Shared pretrained parameters. No training claims."""
from pathlib import Path
import sys,os,hashlib,json,time,datetime,argparse,statistics
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from studio.environment import setup,actual,ASSETS
def timestamp():return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds")
# Indices refer to the implementation's zero-based RVQ list. Zero denotes semantic content.
POLICY={"none":[],"semantic":[0],"early1":[1],"late1":[7],"early3":[1,2,3],"late3":[5,6,7],
        "early5":[1,2,3,4,5],"late5":[3,4,5,6,7],"all":[1,2,3,4,5,6,7]}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--device",choices=["cpu","cuda","auto"],default="auto")
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--limit",type=int)
    p.add_argument("--resume",action="store_true")
    a=p.parse_args()
    if not __debug__:raise SystemExit("Do not use -O")
    device=setup(a.device,3)
    import torch,numpy as np
    from vmkit.common import digest,read_jsonl,dump,write_jsonl,code_fingerprint
    from vmkit.model import VoiceMark,load_audio
    from vmkit.metrics import quality
    from studio.replica import Replica,class_ids
    from studio.signal import pcm,sha
    out=a.out.resolve()
    if (out/"FROZEN.json").exists() or (out.parent/"FROZEN.json").exists():p.error("Use a new output directory")
    core=VoiceMark(ASSETS,device,3)
    replica=Replica(core)
    sources=[(m.parent,r) for m in (ROOT/"core/data/libri32.jsonl",ROOT/"core/data/vctk/test.jsonl") for r in read_jsonl(m)]
    if a.limit:
        if a.limit<1:p.error("Invalid limit")
        sources=sources[:a.limit]
    protocol=dict(design=POLICY,scope="inference_only",count=len(sources),environment=actual(device),
                  script=digest(Path(__file__)),replica=digest(ROOT/"studio/replica.py"),wave=digest(ROOT/"studio/signal.py"),
                  reference=code_fingerprint(),weights=core.lock["revision"],ids=[r["id"] for _,r in sources])
    if (out/"protocol.json").is_file():
        assert a.resume and json.loads((out/"protocol.json").read_text(encoding="utf8"))==protocol
    else:dump(out/"protocol.json",protocol)
    rows=[]
    with torch.inference_mode():
        for i,(src,r) in enumerate(sources):
            uid=r["id"]
            path=src/r["audio"]
            assert digest(path)==r["audio_sha256"]
            rec=out/"rows"/(uid+".json")
            if rec.exists():
                stored=json.loads(rec.read_text(encoding="utf8"))
                assert stored["id"]==uid and stored["input"]==digest(path)
                for e in stored["conditions"]:assert digest(out/e["file"])==e["sha256"]
                rows.append(stored)
                continue
            then=time.perf_counter()
            started=timestamp()
            x,b=pcm(load_audio(path))
            truth=r["watermark"]
            parts=replica.features(x)
            updates=replica.changes(parts,truth,include_semantic=True)
            official=core.embed(x,truth)["recon_wm"]
            old,b1=pcm(official)
            ref_score,ref_bits,ref_frames=core.model.detect_watermark(core.tensor(old))
            ref_pred="".join(map(str,ref_bits[0].tolist()))
            score,pred,frame,logits=replica.decode(old)
            row=dict(id=uid,speaker=r["speaker"],input=digest(path),source=r["source"],started=started,
                     truth=truth,lookup=class_ids(truth),reference_wav=sha(b1),reference_score=float(ref_score),
                     reference_pred=ref_pred,replica_score_same_input=score,replica_pred_same_input=pred,
                     score_delta=abs(score-float(ref_score)),max_frame_delta=float(np.abs(ref_frames[0].cpu().numpy()-frame).max()),
                     shape=list(parts[0].shape),conditions=[])
            for name,active in POLICY.items():
                signal=replica.reconstruct(parts,updates,active,len(x))
                y,wav=pcm(signal)
                if name=="all":
                    row["float_delta"]=float(np.max(np.abs(official-signal)))
                    row["identical_wav"]=sha(wav)==row["reference_wav"]
                save=out/"audio"/uid/(name+".wav")
                save.parent.mkdir(exist_ok=True,parents=True)
                save.write_bytes(wav)
                sc,bits,_,l=replica.decode(y)
                row["conditions"].append(dict(policy=name,file=save.relative_to(out).as_posix(),
                     sha256=sha(wav),score=sc,pred=bits,truth=truth if active else None,
                     errors=sum(a!=b for a,b in zip(bits,truth)) if active else None,
                     si_snr_db=quality(x,y)["si_snr_db"]))
            row["seconds"]=time.perf_counter()-then
            dump(rec,row)
            rows.append(row)
            print(i+1,uid,"max difference",row["float_delta"],row["score_delta"],row["identical_wav"],flush=True)
    write_jsonl(out/"results.jsonl",rows)
    dump(out/"complete.json",dict(records=len(rows),conditions=len(rows)*len(POLICY),
         same_pcm=sum(x["identical_wav"] for x in rows),
         same_pred=sum(x["reference_pred"]==x["replica_pred_same_input"] for x in rows),
         max_frame_delta=max(x["max_frame_delta"] for x in rows),max_float_delta=max(x["float_delta"] for x in rows),
         table_sha256=digest(out/"results.jsonl"),protocol_sha256=digest(out/"protocol.json"),end=timestamp()))
if __name__=="__main__":main()
