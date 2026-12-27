"""A fresh, fixed 100-label enrollment test on previously sampled VCTK recordings."""
from pathlib import Path
from collections import defaultdict,Counter
import hashlib,json,math,sys,os,time,subprocess,argparse
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"core")]
from lab.trial import sha,read,now,manifest,transcode,ffmpeg,verify_row
from studio.environment import setup,actual,ASSETS
from studio.registry import prepare,describe
from studio.decision import LABELS,validate_bits
from vmkit.common import dump,read_jsonl,code_fingerprint
BOOK=ROOT/"samples/registry100.json"
PLAN=ROOT/"lab/registry_plan.json"
PICKS=ROOT/"lab/registry100.jsonl"
KINDS=("clean","unknown","registered")
ORDER=list(KINDS)+["opus_"+k for k in KINDS]

def digest(value):return hashlib.sha256(value.encode("utf8")).digest()

def labels():
    pool=[int(word,2) for word in LABELS.values()]
    order=sorted(range(65536),key=lambda x:digest(f"vm-expanded-codebook-v1:{x:016b}"))
    result=[dict(name=name,bits=word) for name,word in LABELS.items()]
    for i in order:
        if min((x^i).bit_count() for x in pool)>=5:
            pool.append(i)
            result.append(dict(name=f"VM-{len(pool):03d}",bits=f"{i:016b}"))
            if len(pool)==100:break
    assert len(result)==100
    return result

def draw(uid,bank):
    count=0
    while True:
        n=int.from_bytes(digest(f"vm-reg-unknown-v1:{uid}:{count}")[:2],"big")
        code=format(n,"016b")
        if code not in bank:return code
        count+=1

def selection():
    # Only read identifiers and source descriptors. The VCTK detection records are not accessed.
    lib=labels()
    bank=prepare(lib)
    words=list(bank)
    assert describe(bank)["minimum"]==5 and describe(bank)["radius"]==1
    assert describe(dict(zip(LABELS.values(),LABELS)))["radius"]==2
    excluded={v["speaker"] for v in read_jsonl(ROOT/"core/data/vctk/test.jsonl")}
    pool=defaultdict(list)
    for row in manifest("vctk"):
        if row["speaker"] not in excluded:pool[row["speaker"]].append(row)
    people=sorted(pool,key=lambda s:digest("vm-reg-speaker-v1:"+s))[:100]
    assert len(people)==100
    records=[]
    for i,sp in enumerate(people):
        items=sorted(pool[sp],key=lambda x:digest("vm-reg-audio-v1:"+x["id"]))[:10]
        assert len(items)==10
        for j,v in enumerate(items):
            one={k:v[k] for k in ("id","speaker","audio","input_sha256","duration")}
            one.update(unknown=draw(v["id"],bank),registered=words[(i+7*j)%100])
            records.append(one)
    assert len(records)==len({r["input_sha256"] for r in records})==1000
    assert set(Counter(v["registered"] for v in records).values())=={10}
    return lib,records

def checked():
    lib,data=selection()
    assert lib==read(BOOK) and data==read_jsonl(PICKS)
    return lib,data

def assets():
    files=[Path(__file__).resolve(),BOOK,PLAN,PICKS,ROOT/"studio/registry.py",ROOT/"studio/labels.json",
           ROOT/"studio/decision.py",ROOT/"studio/replica.py",ROOT/"studio/environment.py",
           ROOT/"lab/vctk.jsonl",ROOT/"lab/trial.py",ROOT/"core/data/vctk/test.jsonl"]
    return {p.relative_to(ROOT).as_posix():sha(p) for p in files}

def validate(row,item,index,base,full):
    assert row["index"]==index and all(row[k]==item[k] for k in ("id","speaker","audio","input_sha256","duration"))
    assert [x["kind"] for x in row["traces"]]==ORDER
    assert math.isfinite(row["seconds"]) and row["seconds"]>0
    if full:
        assert sha(ROOT/"dataset"/item["audio"])==item["input_sha256"]
        verify_row(row,base,item,index,ORDER)
    for v in row["traces"]:
        key=v["kind"];what=key.removeprefix("opus_")
        assert v["truth"]==(None if what=="clean" else item[what])
        assert v["file"]==f"audio/{item['id']}/{key}.wav"
        assert 0<=v["score"]<=1 and v["samples"]>0
        validate_bits(v["pred"])
        if key.startswith("opus_"):assert v["opus"]==f"audio/{item['id']}/{what}.opus"
        else:assert "opus" not in v
        if v["truth"]:assert v["errors"]==sum(a!=b for a,b in zip(v["pred"],v["truth"]))

def run(a):
    lib,data=checked()
    src=data[:a.limit]
    ff=ffmpeg()
    dev=setup(a.device,a.threads)
    from vmkit.model import VoiceMark,load_audio,save_audio
    from studio.replica import Replica
    from vmkit.metrics import quality
    base=VoiceMark(ASSETS,dev,a.threads)
    net=Replica(base)
    info=dict(version=1,environment=actual(dev),code=assets(),components=code_fingerprint(),labels=describe(prepare(lib)),
              files=len(src)*len(ORDER),count=len(src),order=ORDER,inputs="VCTK 100 x 10, unmodified source FLAC",
              algorithm="studio.replica.Replica",model=base.lock["revision"],
              weights={v["path"]:v["sha256"] for v in base.lock["files"] if v["path"].endswith((".pt",".pth"))},
              codec="libopus 24 kb/s mono VOIP",ffmpeg=dict(sha256=sha(Path(ff)),
                    version=subprocess.check_output([ff,"-version"],encoding="utf8",text=True).splitlines()[0]))
    out=a.out.resolve()
    p=out/"protocol.json"
    if p.exists():
        if not a.resume or read(p)!=info:raise ValueError("Different settings or missing --resume")
    else:dump(p,info)
    start=now();t=time.perf_counter();fresh=0
    print("Start",start,dev,info["labels"],len(src),flush=True)
    for i,v in enumerate(src):
        if (out/"PAUSE").is_file():raise SystemExit(75)
        uid=v["id"]
        result=out/"rows"/(uid+".json")
        if result.exists():
            validate(read(result),v,i,out,True)
            continue
        begin=time.perf_counter()
        record={k:v[k] for k in ("id","speaker","audio","input_sha256","duration")}
        record.update(started=now(),index=i,traces=[])
        folder=out/"audio"/uid;folder.mkdir(exist_ok=True,parents=True)
        f=ROOT/"dataset"/v["audio"]
        assert sha(f)==v["input_sha256"]
        clean=folder/"clean.wav"
        save_audio(clean,load_audio(f))
        x=load_audio(clean)
        for key in ORDER:
            kind=key.removeprefix("opus_")
            truth=v.get(kind)
            output=folder/(key+".wav")
            row={}
            if key.startswith("opus_"):
                stream=folder/(kind+".opus")
                transcode(ff,folder/(kind+".wav"),stream,output)
                row.update(opus=stream.relative_to(out).as_posix(),opus_sha256=sha(stream))
            elif truth is not None:row["clip_fraction"]=save_audio(output,net.embed(x,truth))
            y=load_audio(output)
            prob,pred,_,_=net.decode(y)
            row.update(kind=key,truth=truth,score=prob,pred=pred,samples=len(y),
                       file=output.relative_to(out).as_posix(),file_sha256=sha(output))
            if truth is not None:row["errors"]=sum(old!=new for old,new in zip(truth,pred))
            if key!="clean":row["si_snr_db"]=quality(x,y)["si_snr_db"]
            record["traces"].append(row)
        fresh+=1
        record.update(seconds=time.perf_counter()-begin,ended=now())
        validate(record,v,i,out,True)
        dump(result,record)
        if fresh in (1,2,10) or fresh%25==0 or i+1==len(src):
            print(now(),i+1,len(src),uid,round(time.perf_counter()-t,2),"s for",fresh,flush=True)
    summary=out/"results.jsonl";finish=out/"complete.json"
    values=[]
    for i,v in enumerate(src):
        row=read(out/"rows"/(v["id"]+".json"))
        validate(row,v,i,out,True)
        values.append(row)
    if finish.exists():
        assert read_jsonl(summary)==values and read(finish)["table_sha256"]==sha(summary)
    else:
        tmp=summary.with_suffix(".part")
        with tmp.open("w",encoding="utf-8",newline="\n") as f:
            for row in values:print(json.dumps(row,ensure_ascii=False,separators=(",",":"),allow_nan=False),file=f)
        tmp.replace(summary)
        dump(finish,dict(count=len(values),protocol_sha256=sha(p),table_sha256=sha(summary),
                        invocation_started=start,invocation_count=fresh,ended=now()))
    print(now(),"Complete 100 labels",len(values),sha(summary),flush=True)

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out",required=True,type=Path)
    ap.add_argument("--device",choices=("auto","cpu","cuda"),default="auto")
    ap.add_argument("--threads",type=int,default=2)
    ap.add_argument("--limit",type=int)
    ap.add_argument("--resume",action="store_true")
    ap.add_argument("--manifest-only",action="store_true",help="Generate only the protocol inputs under a new --out")
    a=ap.parse_args()
    if not __debug__ or not 1<=a.threads<=16 or a.limit is not None and not 1<=a.limit<=1000:ap.error("Invalid settings")
    dest=a.out.resolve()
    if any((p/"FROZEN.json").is_file() for p in (dest,*dest.parents)):ap.error("Use a separate output directory")
    if a.manifest_only:
        lib,data=selection()
        dest.mkdir(exist_ok=False,parents=True)
        with (dest/BOOK.name).open("x",encoding="utf8",newline="\n") as f:print(json.dumps(lib,ensure_ascii=False,indent=2),file=f)
        with (dest/PICKS.name).open("x",encoding="utf8",newline="\n") as f:
            for r in data:print(json.dumps(r,ensure_ascii=False,separators=(",",":")),file=f)
        print("Selected",len(data),"recordings",describe(prepare(lib)))
        return
    run(a)

if __name__=="__main__":main()
