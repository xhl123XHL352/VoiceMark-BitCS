"""Blind ASR and voice comparison inputs for the paired F5 extension.

This stage never sees or edits the watermark detection results. The language is
fixed by corpus. Predictions are generated from the stored audio alone.
"""
from pathlib import Path
import sys,time,os,math,argparse,unicodedata,re,json,hashlib,statistics
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"core")]
from lab.trial import now,read,sha,DIRECT,NEW
from lab.scale import ALL,plans,prior,track
from studio.environment import setup,actual
from vmkit.common import dump,read_jsonl
EXT=ROOT/"labpack"
WHISPER=EXT/"source/openai-whisper-20240930"
WEIGHTS={"en":("base.en.pt","25a8566e1d0c1e2231d1c762132cd20e0f96a85d16145c3a00adf5d1ac670ead"),
         "zh":("base.pt","ed3a0b6b1c0edf879ad9b11b1af5a0e6ab5db9205f891f668f8b0e6c6326e34e")}
CAMP=EXT/"voice/cosy/campplus.onnx"
MODEL="a6ac6a63997761ae2997373e2ee1c47040854b4b759ea41ec48e4e42df0f4d73"
STEPS=("source","generated")

def tokens(value,lang):
    if lang=="zh":
        return [c for c in unicodedata.normalize("NFKC",value).upper() if c.isalnum()]
    assert lang=="en"
    return re.findall("[A-Z0-9]+",value.upper().replace("'","").replace("’",""))

def distance(ref,hyp,lang):
    a=tokens(ref,lang);b=tokens(hyp,lang)
    assert a,"Empty reference"
    v=list(range(len(b)+1))
    for i,w in enumerate(a):
        line=[i+1]
        for j,u in enumerate(b):line.append(min(line[-1]+1,v[j+1]+1,v[j]+(w!=u)))
        v=line
    return {"units":len(a),"recognized":len(b),"edits":v[-1]}

def inputs(name,trials,scale,mode,limit=None):
    jobs,t=plans(name,trials,limit)
    paths=[]
    if mode=="source":
        origin=trials/name
        for job in jobs:
            if job["kind"]!="clean":continue
            paths.append(dict(corpus=name,id=job["id"],speaker=job["speaker"],kind="source",
                         file=job["prompt"],sha256=job["prompt_sha256"],text=job["ref_text"]))
        return origin,paths,t
    assert mode=="generated"
    origin=scale/name/"synth"
    clips,table=prior(origin)
    assert len(clips)>=len(jobs)
    if limit is None:assert len(clips)==len(jobs)
    for job,clip in zip(jobs,clips):
        assert all(clip[key]==item for key,item in job.items())
        assert clip["file"]=="audio/"+track(job)+".wav"
        paths.append(dict(corpus=name,id=job["id"],speaker=job["speaker"],kind=job["kind"],
                     file=clip["file"],sha256=clip["sha256"],text=job["target_text"]))
    return origin,paths,table

def lang_of(name):return "zh" if name=="mandarin" else "en"

def sources():
    filenames=[ROOT/p for p in ("lab/content_plan.json","lab/content.py","lab/scale.py","lab/trial.py",
                     "studio/environment.py","lab/clone_text.jsonl")]
    filenames+=sorted((WHISPER/"whisper").glob("*.py"))
    return {f.relative_to(ROOT).as_posix():sha(f) for f in filenames}

class Checker:
    def __init__(self,dev,threads):
        import onnxruntime as ort,whisper
        import torch
        assert whisper.__version__=="20240930" and Path(whisper.__file__).resolve().is_relative_to(WHISPER)
        assert sha(CAMP)==MODEL
        config=ort.SessionOptions()
        config.intra_op_num_threads=threads;config.inter_op_num_threads=1
        self.cfg=dict(threads=threads,device=dev,camp=MODEL,onnx=ort.__version__,whisper=whisper.__version__,
                      asr=dict(task="transcribe",temperature=0.,fp16=False,condition_on_previous_text=False))
        self.session=ort.InferenceSession(str(CAMP),config,providers=["CPUExecutionProvider"])
        self.key=self.session.get_inputs()[0].name
        self.language=None
        self.dev=dev
    def configure(self,lang):
        import whisper
        if self.language==lang:return
        model,h=WEIGHTS[lang]
        path=EXT/model
        assert sha(path)==h
        self.net=whisper.load_model(str(path),device=self.dev).eval()
        self.language=lang
        self.cfg.update(language=lang,model=model,weights=h)
    def process(self,f):
        import soundfile as sf,torchaudio,torch,numpy as np
        values,sr=sf.read(f,dtype="float32")
        assert values.ndim==1 and len(values)>0 and sr in (16000,24000) and np.isfinite(values).all()
        audio=torch.from_numpy(values)
        if sr!=16000:audio=torchaudio.functional.resample(audio,sr,16000)
        with torch.no_grad():
            # No text or speaker inputs are passed to these systems.
            hyp=self.net.transcribe(audio,language=self.language,verbose=None,**self.cfg["asr"])["text"].strip()
            feat=torchaudio.compliance.kaldi.fbank(audio[None],num_mel_bins=80,dither=0.,sample_frequency=16000)
            feat-=feat.mean(dim=0,keepdim=True)
            vec=self.session.run(None,{self.key:feat.unsqueeze(0).numpy()})[0].flatten()
        assert len(vec)==192 and np.isfinite(vec).all() and np.linalg.norm(vec)>0
        return dict(transcript=hyp,vector=(vec/np.linalg.norm(vec)).tolist(),samples=len(audio))

def validate(item,result):
    assert all(result[key]==v for key,v in item.items())
    assert math.isfinite(result["seconds"]) and result["seconds"]>0 and result["samples"]>0
    assert len(result["vector"])==192 and abs(sum(x*x for x in result["vector"])-1)<1e-5
    assert isinstance(result["transcript"],str)
    q=distance(item["text"],result["transcript"],lang_of(item["corpus"]))
    assert all(result[k]==v for k,v in q.items())

def write_table(base,rows,start):
    table=base/"results.jsonl"
    done=base/"complete.json"
    if done.exists():
        assert prior(base)[0]==rows
        return
    tmp=table.with_suffix(".part")
    with tmp.open("w",encoding="utf8",newline="\n") as f:
        for row in rows:print(json.dumps(row,ensure_ascii=False,separators=(",",":"),allow_nan=False),file=f)
    tmp.replace(table)
    dump(done,dict(count=len(rows),table_sha256=sha(table),protocol_sha256=sha(base/"protocol.json"),
                   invocation_started=start,ended=now()))

def run(a,checker,dev,mode,name):
    lang=lang_of(name)
    origin,jobs,table=inputs(name,a.trials,a.scale,mode,a.limit)
    base=a.out/name/mode
    meta=base/"protocol.json"
    checker.configure(lang)
    protocol=dict(version=1,corpus=name,step=mode,environment=actual(dev),count=len(jobs),
             source_table=table,code=sources(),settings=checker.cfg)
    if meta.is_file():
        if not a.resume:raise ValueError("Use --resume to reuse verified rows")
        assert read(meta)==protocol,"Different environment or source"
    else:dump(meta,protocol)
    start=now();t=time.perf_counter();fresh=0;rows=[]
    print(start,mode,name,len(jobs),dev,checker.cfg["model"],flush=True)
    for i,job in enumerate(jobs):
        if (a.out/"PAUSE").exists():raise SystemExit(75)
        file=origin/job["file"]
        assert file.resolve().is_relative_to(origin) and sha(file)==job["sha256"]
        ref=base/"rows"/(track(job)+".json")
        if not ref.exists():
            begin=now();then=time.perf_counter()
            reading=checker.process(file)
            elapsed=time.perf_counter()-then
            dump(ref,dict(**job,**reading,**distance(job["text"],reading["transcript"],lang),
                   seconds=elapsed,started=begin,ended=now()))
            fresh+=1
            if fresh in (1,5,10) or (i+1)%50==0 or i+1==len(jobs):
                print(now(),mode,name,i+1,len(jobs),round(time.perf_counter()-t,2),"s for",fresh,flush=True)
        result=read(ref)
        validate(job,result)
        rows.append(result)
    write_table(base,rows,start)
    print(now(),"Complete",mode,name,len(rows),sha(base/"results.jsonl"),flush=True)

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("step",choices=(*STEPS,"all"))
    ap.add_argument("sets",nargs="+",choices=ALL)
    ap.add_argument("--trials",type=Path,default=ROOT/"records/trials")
    ap.add_argument("--scale",type=Path,default=ROOT/"records/scale")
    ap.add_argument("--out",type=Path,required=True)
    ap.add_argument("--device",choices=("auto","cpu","cuda"),default="auto")
    ap.add_argument("--threads",type=int,default=2)
    ap.add_argument("--limit",type=int)
    ap.add_argument("--resume",action="store_true")
    a=ap.parse_args()
    if not __debug__ or not 1<=a.threads<=16 or a.limit is not None and a.limit<1:ap.error("Invalid arguments")
    if len(set(a.sets))!=len(a.sets):ap.error("Repeated corpus")
    for k in ("out","trials","scale"):setattr(a,k,getattr(a,k).resolve())
    if any((x/"FROZEN.json").exists() for x in (a.out,*a.out.parents)):ap.error("Use an unsealed location")
    os.environ.update(HF_HUB_OFFLINE="1",TRANSFORMERS_OFFLINE="1",NUMBA_NUM_THREADS="1")
    sys.path.extend(str(p) for p in (WHISPER,EXT/"site",EXT/"optional"))
    dev=setup(a.device,a.threads)
    checker=Checker(dev,a.threads)
    for name in a.sets:
        for mode in (STEPS if a.step=="all" else [a.step]):run(a,checker,dev,mode,name)

if __name__=="__main__":main()
