"""Build or audit local ZIPs. Each file belongs to exactly one group. No networking."""
from pathlib import Path
from zipfile import ZipFile,ZIP_STORED,ZIP_DEFLATED,ZipInfo
import os,sys,hashlib,argparse,json,time
ROOT=Path(__file__).resolve().parents[1]
GROUPS={
 "02-core":("core/assets/voicemark/voicemark.pth","core/assets/voicemark/speechtokenizer/pretrained_model/SpeechTokenizer.pt"),
 "03-cpu":("runtime",),
 "04-inputs":("dataset",),
 "05-recordings":("records",),
 "06-lab":("labpack/site","labpack/site_mask","labpack/site_cosy","labpack/src","labpack/source",
           "labpack/bins","labpack/optional","labpack/wb.c","labpack/wb.dll"),
 "07-f5-vocos":("labpack/voice/f5","labpack/voice/vocos"),
 "08-cosyvoice":("labpack/voice/cosy",),
 "09-maskgct":("labpack/voice/mask",),
 "10-w2v":("labpack/voice/w2v",),
 "11-baselines-whisper":("labpack/extra","labpack/base.en.pt","labpack/base.pt"),
 "12-cuda":("accelerator",),
}
NAMES={"02-core":"核心权重","03-cpu":"Windows 便携环境","04-inputs":"原始语料",
       "05-recordings":"逐条实测音频与原始记录","06-lab":"扩展实验环境","07-f5-vocos":"F5-TTS 与 Vocos 权重",
       "08-cosyvoice":"CosyVoice 权重","09-maskgct":"MaskGCT 权重","10-w2v":"W2V-BERT 权重",
       "11-baselines-whisper":"基线与语音识别权重","12-cuda":"Windows CUDA 加速环境"}
def skip(p):
    return (p.suffix.lower() in (".pyc",".pyo") or "__pycache__" in p.parts
           or p.name.lower() in (".ds_store","desktop.ini","thumbs.db"))

def paths(group):
    for root in GROUPS[group]:
        p=ROOT/root
        if root=="labpack/optional" and not p.exists():continue
        if not p.exists():raise FileNotFoundError(root)
        if p.is_file():
            yield p
        else:
            for item in sorted(p.rglob("*")):
                if item.is_file() and not skip(item):
                    if item.is_symlink() or not item.resolve().is_relative_to(ROOT):raise ValueError(item)
                    yield item
def sha(fp,target=None):
    h=hashlib.sha256()
    for chunk in iter(lambda:fp.read(2**20),b""):
        h.update(chunk)
        if target is not None:target.write(chunk)
    return h.hexdigest()

def hashpath(p):
    with p.open("rb") as f:return sha(f)
def zdigest(p,name):
    with p.open(name) as f:return sha(f)

def pack(group,output):
    start=time.perf_counter()
    filename="VoiceMark-"+group+".zip"
    target=output/filename
    stem=ROOT/"locks"/(group+".jsonl")
    if stem.exists() or target.exists():raise ValueError("Existing archive or lock, will not overwrite: "+group)
    temp=target.with_suffix(".part")
    print("Start",group,flush=True)
    output.mkdir(parents=True,exist_ok=True)
    stem.parent.mkdir(exist_ok=True)
    items=[]
    seen=set()
    with ZipFile(temp,"x",allowZip64=True) as z:
        for f in paths(group):
            name=f.relative_to(ROOT).as_posix()
            if name.casefold() in seen:raise ValueError("Duplicate "+name)
            seen.add(name.casefold())
            if any(p in name.split("/") for p in (".git",".env",".ssh",".cache")) or name.lower().endswith((".key",".pem",".pfx",".kdbx")):
                if not (name.endswith(("/certifi/cacert.pem","/botocore/cacert.pem")) and b"PRIVATE KEY" not in f.read_bytes() and b"BEGIN CERTIFICATE" in f.read_bytes()):
                    raise ValueError("Inspect private or cache file: "+name)
            n=f.stat().st_size
            # No machine-local paths, mtimes or NTFS extras in portable archives.
            zi=ZipInfo("VoiceMark/"+name,date_time=(1980,1,1,0,0,0))
            zi.external_attr=0o100644<<16
            zi.create_system=3
            # Store large models losslessly without recompression. Light compression of text.
            compress=n<3*2**20 and f.suffix.lower() not in (".flac",".opus",".npz",".jpg",".webp",".zip",".wav")
            zi.compress_type=ZIP_DEFLATED if compress else ZIP_STORED
            zi._compresslevel=1 if compress else None
            zi.file_size=n
            with f.open("rb") as src, z.open(zi,"w",force_zip64=n>=2**31) as dst:
                h=sha(src,dst)
            assert zi.file_size==n
            items.append(dict(path=name,bytes=n,sha256=h))
            if len(items)%10000==0:print("Stored",group,len(items),flush=True)
    assert items
    with ZipFile(temp) as z:
        assert len(z.infolist())==len(items)
        for item in items:
            name="VoiceMark/"+item["path"]
            assert z.getinfo(name).file_size==item["bytes"] and zdigest(z,name)==item["sha256"],name
    h=hashpath(temp)
    temp.rename(target)
    with stem.open("x",encoding="utf8",newline="\n") as f:
        for v in items:print(json.dumps(v,separators=(",",":"),ensure_ascii=False),file=f)
    result=dict(group=group,name=filename,title=NAMES[group],files=len(items),bytes=target.stat().st_size,
                extracted_bytes=sum(x["bytes"] for x in items),sha256=h,manifest_sha256=hashpath(stem))
    meta=output/(group+".json")
    meta.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
    print("Verified",group,len(items),result["extracted_bytes"],h,round(time.perf_counter()-start,1),"s",flush=True)

def summary(output):
    records=[]
    names=set()
    for group in GROUPS:
        item=json.loads((output/(group+".json")).read_text(encoding="utf-8"))
        assert item["group"]==group and item["name"]=="VoiceMark-"+group+".zip"
        p=output/item["name"]
        assert item["bytes"]==p.stat().st_size and item["sha256"]==hashpath(p)
        lock=ROOT/"locks"/(group+".jsonl")
        assert hashpath(lock)==item["manifest_sha256"]
        files=[json.loads(s)["path"] for s in lock.read_text(encoding="utf8").splitlines()]
        assert len(files)==len(set(files))==item["files"] and not names.intersection(files)
        assert set(files)=={x.relative_to(ROOT).as_posix() for x in paths(group)}
        names.update(files);records.append(item)
    top=ROOT/"locks/packs.json"
    with top.open("x",encoding="utf8",newline="\n") as f:
        print(json.dumps(records,ensure_ascii=False,indent=2),file=f)
    print("All resource packages verified",len(records),len(names),flush=True)

if __name__=="__main__":
    if not __debug__:raise SystemExit("Use standard Python, without -O")
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("names",nargs="+",choices=(*GROUPS,"finalize"))
    ap.add_argument("--out",type=Path,required=True)
    args=ap.parse_args()
    for group in args.names:
        if group=="finalize":summary(args.out.resolve())
        else:pack(group,args.out.resolve())
