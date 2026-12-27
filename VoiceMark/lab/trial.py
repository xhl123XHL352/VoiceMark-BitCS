"""Generate paired WAVs and decode them independently, retaining every processed file."""
import sys,os,hashlib,json,csv,subprocess,shutil,datetime as dt,time,argparse,platform,re
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from studio.environment import setup,actual,ASSETS
from studio.decision import validate_bits,LABELS
LAB=ROOT/"lab"
DIRECT=("libri","vctk")
NEW=("dev-clean","dev-other","mandarin")
SETS=DIRECT+("open",)+NEW
def now():return dt.datetime.now(dt.timezone.utc).isoformat(timespec="milliseconds")
def read(p):return json.loads(p.read_text(encoding="utf-8-sig"))
def sha(p):
    h=hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda:f.read(1024*1024),b""):h.update(b)
    return h.hexdigest()

def manifest(name):
    if name=="open":
        with (LAB/"open.csv").open(encoding="utf-8-sig",newline="") as f:
            rows=[{**r,"audio":f"open/{r['id']}.flac","duration":float(r["duration"])} for r in csv.DictReader(f)]
    else:
        rows=[json.loads(l) for l in (LAB/(name+".jsonl")).read_text(encoding="utf8").splitlines() if l]
    seen=set()
    for r in rows:
        uid=r["id"]
        if not re.fullmatch("[A-Za-z0-9_-]+",uid) or uid in seen:raise ValueError("Invalid id "+uid)
        seen.add(uid)
        if name in DIRECT:
            r["input_sha256"]=r["audio_sha256"]
            validate_bits(r["watermark"])
        else:
            if validate_bits(r["registered"]) not in LABELS.values() or validate_bits(r["unknown"]) in LABELS.values():
                raise ValueError("Wrong registration condition for "+uid)
        if not (ROOT/"dataset"/r["audio"]).resolve().is_relative_to((ROOT/"dataset").resolve()):
            raise ValueError("Invalid dataset path")
    return rows

def ffmpeg():
    p=ROOT/"labpack/bins/ffmpeg.exe"
    if os.name=="nt" and p.is_file():return str(p)
    if shutil.which("ffmpeg"):return shutil.which("ffmpeg")
    raise RuntimeError("Opus requires ffmpeg with libopus.")
def transcode(ff,source,opus,wav):
    common=[ff,"-hide_banner","-loglevel","error","-nostdin","-y","-threads","1"]
    subprocess.run([*common,"-i",str(source),"-map_metadata","-1","-ac","1","-c:a","libopus",
                    "-b:a","24k","-application","voip","-bitexact",str(opus)],check=True,timeout=60)
    subprocess.run([*common,"-i",str(opus),"-map_metadata","-1","-ac","1","-ar","16000",
                    "-c:a","pcm_s16le","-bitexact",str(wav)],check=True,timeout=60)

def verify_row(row,parent,item,idx,expected):
    if any(row.get(k)!=item[k] for k in ("id","input_sha256","speaker")) or row["index"]!=idx:
        raise ValueError("Previous row disagrees with the input manifest")
    if [s["kind"] for s in row["traces"]]!=expected:raise ValueError("Incomplete trial")
    for s in row["traces"]:
        for key in ("file","opus"):
            if key in s and sha(parent/s[key])!=s[key+"_sha256"]:raise ValueError("File changed: "+s[key])

def run(net,a,name):
    from vmkit.common import dump,stable_seed,code_fingerprint
    from vmkit.model import load_audio,save_audio
    from vmkit.metrics import candidates,bit_metrics,quality
    import torch
    src=manifest(name)
    clip=src[:a.limit] if a.limit else src
    if not clip:raise ValueError("No inputs")
    direct=name in DIRECT
    use_codec=name in NEW
    kinds=["clean","marked"] if direct else ["clean","unknown","registered"]
    expected=kinds+(["opus_"+x for x in kinds] if use_codec else [])
    out=a.out/name
    top=out/"protocol.json"
    ff=ffmpeg() if use_codec else None
    p=dict(version=2,corpus=name,rows=len(clip),manifest_length=len(src),trace_order=expected,
           model_revision=net.lock["revision"],epoch=int(net.load_report["epoch"]),
           weights={v["path"]:v["sha256"] for v in net.lock["files"] if v["path"].endswith((".pth",".pt"))},
           settings=dict(seed=2025,input="16 kHz mono first channel PCM16 WAV",save="full WAV including clean",
                         codebook="10 fixed labels" if not direct else "true code plus 99 unique random codes per sample",
                         codec="libopus 24k VOIP mono, then PCM16 16k" if use_codec else None),
           environment=actual(net.device),core=code_fingerprint(),
           files={v.relative_to(ROOT).as_posix():sha(v) for v in [Path(__file__).resolve(),ROOT/"studio/environment.py",
                  ROOT/"studio/decision.py",ROOT/"studio/labels.json",LAB/"design.json",LAB/(name+(".csv" if name=="open" else ".jsonl"))]})
    if use_codec:
        p["ffmpeg"]={"version":subprocess.check_output([ff,"-version"],text=True,encoding="utf8").splitlines()[0],"sha256":sha(Path(ff))}
    if top.exists():
        if not a.resume or read(top)!=p:raise ValueError("Existing run or settings changed. Choose a fresh --out or --resume.")
    else:dump(top,p)
    print("Begin",name,len(clip),p["environment"],flush=True)
    ts=now()
    start=time.perf_counter()
    done=0
    for idx,r in enumerate(clip):
        uid=r["id"]
        source=ROOT/"dataset"/r["audio"]
        if sha(source)!=r["input_sha256"]:raise ValueError("Source digest "+uid)
        folder=out/"audio"/uid
        record=out/"rows"/(uid+".json")
        if record.exists():
            verify_row(read(record),out,r,idx,expected)
            continue
        folder.mkdir(parents=True,exist_ok=True)
        t=time.perf_counter()
        row={k:r[k] for k in ("id","speaker","input_sha256","duration","audio")}
        row.update(index=idx,corpus=name,started=now(),traces=[])
        clean=folder/"clean.wav"
        save_audio(clean,load_audio(source))
        x=load_audio(clean)
        for key in expected:
            op=key.startswith("opus_")
            kind=key.removeprefix("opus_")
            truth=None if kind=="clean" else (r["watermark"] if direct else r[kind])
            wav=folder/(key+".wav")
            meta={}
            if op:
                opus=folder/(kind+".opus")
                transcode(ff,folder/(kind+".wav"),opus,wav)
                meta.update(opus=opus.relative_to(out).as_posix(),opus_sha256=sha(opus))
            elif truth is not None:
                marked=net.embed(x,truth)["recon_wm"]
                meta["clip_fraction"]=save_audio(wav,marked)
            y=load_audio(wav)
            score,pred=net.decode(y)
            validate_bits(pred)
            if not 0<=score<=1:raise ValueError("Invalid score")
            if truth is not None:
                meta["errors"]=sum(a!=b for a,b in zip(pred,truth))
                if direct:
                    bank=candidates(truth,stable_seed(2025,uid+":bank"))
                    meta["bank"]=bit_metrics(truth,pred,bank)
            if key!="clean":meta["si_snr_db"]=quality(x,y)["si_snr_db"]
            row["traces"].append(dict(kind=key,truth=truth,score=score,pred=pred,samples=len(y),
                       file=wav.relative_to(out).as_posix(),file_sha256=sha(wav),**meta))
        row.update(seconds=time.perf_counter()-t,ended=now())
        dump(record,row)
        done+=1
        if done in (1,2,5,10) or done%50==0 or idx+1==len(clip):
            print(now(),name,idx+1,len(clip),uid,round(time.perf_counter()-start,1),"s",flush=True)
        if (a.out/"PAUSE").exists():
            print("Safe stop. Remove PAUSE and use --resume.",flush=True)
            raise SystemExit(75)
    table=out/"results.jsonl"
    temp=table.with_suffix(".part")
    with temp.open("w",encoding="utf8",newline="\n") as f:
        for i,r in enumerate(clip):
            row=read(out/"rows"/(r["id"]+".json"))
            verify_row(row,out,r,i,expected)
            f.write(json.dumps(row,ensure_ascii=False,allow_nan=False)+"\n")
    temp.replace(table)
    dump(out/"complete.json",dict(count=len(clip),signals=len(clip)*len(expected),protocol_sha256=sha(top),
          table_sha256=sha(table),this_invocation_started=ts,ended=now(),this_invocation_rows=done))
    print("Complete",name,sha(table),flush=True)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("sets",choices=SETS,nargs="+")
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--device",choices=["auto","cpu","cuda"],default="auto")
    p.add_argument("--threads",type=int,default=3)
    p.add_argument("--limit",type=int)
    p.add_argument("--resume",action="store_true")
    a=p.parse_args()
    if (a.limit is not None and a.limit<1) or not 1<=a.threads<=32:p.error("Invalid limit or threads")
    a.out=a.out.resolve()
    if any((q/"FROZEN.json").exists() for q in [a.out,*a.out.parents] if q==ROOT/"records" or q==a.out):
        p.error("Sealed evidence. Use a fresh output directory.")
    device=setup(a.device,a.threads)
    from vmkit.model import VoiceMark
    model=VoiceMark(ASSETS,device,a.threads)
    for name in a.sets:run(model,a,name)
if __name__=="__main__":main()
