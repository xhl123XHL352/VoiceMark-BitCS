"""Actual zero-shot F5-TTS stress test, separate from the eight-prompt three-engine comparison.

The first pass only sees a PCM prompt, transcripts and a fixed seed. The second pass
performs blind decoding from the saved 24 kHz continuation. Count every attempted prompt.
"""
from pathlib import Path
import argparse,sys,os,json,time,tempfile,contextlib,io,math,importlib.metadata,wave
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"core")]
from lab.trial import now,sha,manifest,read,DIRECT,NEW
from vmkit.common import stable_seed,dump,read_jsonl,code_fingerprint
from studio.environment import setup,actual,ASSETS
from lab.stage import EXT
from lab.clone_text import normalized
from studio.decision import validate_bits
ALL=DIRECT+NEW
VOICE=EXT/"voice"
F5=EXT/"site/f5_tts"

def plans(name,trials,limit):
    base=trials/name
    table=base/"results.jsonl"
    protocol=base/"protocol.json"
    meta=read(base/"complete.json")
    if sha(table)!=meta["table_sha256"] or sha(protocol)!=meta["protocol_sha256"]:
        raise ValueError("Prompt table changed")
    items=manifest(name)
    if name in NEW:
        extra={v["id"]:v for v in read_jsonl(ROOT/"lab/clone_text.jsonl") if v["corpus"]==name}
        assert len(extra)==len(items)
    logs=read_jsonl(table)
    n=limit or len(items)
    assert meta["count"]==len(logs) and n<=len(logs)<=len(items)
    kinds=["clean","marked"] if name in DIRECT else ["clean","unknown","registered"]
    tasks=[]
    for i,item in enumerate(items[:n]):
        rec=logs[i];uid=item["id"]
        assert uid==rec["id"] and item["input_sha256"]==rec["input_sha256"] and item["speaker"]==rec["speaker"]
        tex=item if name in DIRECT else extra[uid]
        assert normalized(tex["ref_text"]) and normalized(tex["target_text"]) and normalized(tex["ref_text"])!=normalized(tex["target_text"])
        for j,kind in enumerate(kinds):
            ref=rec["traces"][j]
            truth=None if kind=="clean" else item["watermark"] if kind=="marked" else item[kind]
            assert ref["kind"]==kind and truth==ref["truth"] and ref["file"]==f"audio/{uid}/{kind}.wav"
            tasks.append(dict(id=uid,index=i,kind=kind,speaker=item["speaker"],corpus=name,
                        prompt=ref["file"],prompt_sha256=ref["file_sha256"],
                        ref_text=tex["ref_text"],target_id=tex["target_id"],target_text=tex["target_text"],
                        seed=stable_seed(2025,uid+":tts")))
    return tasks,meta["table_sha256"]

def configure(tmp,device,threads):
    os.environ.update(MPLCONFIGDIR=str(tmp/"mpl"),HF_HUB_OFFLINE="1",TRANSFORMERS_OFFLINE="1",
        HF_DATASETS_OFFLINE="1",WANDB_DISABLED="true",TOKENIZERS_PARALLELISM="false",TQDM_DISABLE="1",
        TORCH_HOME=str(tmp/"torch"),HF_HOME=str(tmp/"hf"),TEMP=str(tmp),TMP=str(tmp),TMPDIR=str(tmp))
    tempfile.tempdir=str(tmp)
    os.environ["PATH"]=str(EXT/"bins")+os.pathsep+os.environ["PATH"]
    sys.path.extend(str(p) for p in [EXT/"site",EXT/"optional",EXT/"source/jieba-0.42.1",EXT/"source/openai-whisper-20240930"])
    return setup(device,threads)

class Synth:
    def __init__(self,dev):
        from vmkit.assets import verify_group
        self.spec=dict(model="F5TTS_Base",package=importlib.metadata.version("f5-tts"),nfe_step=32,
                  speed=1.,cfg_strength=2.,sway_sampling_coef=-1.,target_rms=.1,remove_silence=False,
                  cross_fade_duration=.15,seed="first uint32 SHA256('2025:<id>:tts') big endian",
                  input="official F5-TTS API, supplied text, automatic silence trimming and reference clipping",
                  output="only generated speech, PCM16 WAV mono at 24 kHz, no reference concatenation",
                  assets={k:verify_group(VOICE/k,k) for k in ("f5","vocos")})
        if self.spec["package"]!="1.1.4":raise RuntimeError("Expected f5-tts==1.1.4")
        from f5_tts.api import F5TTS
        self.model=F5TTS(model=self.spec["model"],ckpt_file=str(VOICE/"f5/F5TTS_Base/model_1200000.safetensors"),
                vocab_file=str(VOICE/"f5/F5TTS_Base/vocab.txt"),vocoder_local_path=str(VOICE/"vocos"),device=dev)
        self.spec["precision"]=str(next(self.model.ema_model.parameters()).dtype)
        self.spec["vocoder_precision"]=str(next(self.model.vocoder.parameters()).dtype)
        self.spec["inference"]={str(f.relative_to(ROOT).as_posix()):sha(f) for f in
                       (F5/"api.py",F5/"infer/utils_infer.py",F5/"model/utils.py",F5/"model/cfm.py")}

    def generate(self,trial,base,task):
        import numpy as np,soundfile as sf
        prompt=trial/task["prompt"]
        if sha(prompt)!=task["prompt_sha256"]:raise ValueError("Changed reference "+task["id"])
        dest=base/"audio"/(task["id"]+"_"+task["kind"]+".wav")
        dest.parent.mkdir(exist_ok=True,parents=True)
        begin=now()
        start=time.perf_counter()
        info=[]
        capture=io.StringIO()
        parent=tempfile.tempdir
        # F5 1.1.4 creates a temporary WAV in preprocessing. Isolate it and record
        # what was actually used, including API clipping, before releasing the file.
        with tempfile.TemporaryDirectory(prefix="prompt-",dir=parent) as section:
            try:
                tempfile.tempdir=section
                with contextlib.redirect_stdout(capture):
                    wav,sr,_=self.model.infer(ref_file=str(prompt),ref_text=task["ref_text"],gen_text=task["target_text"],
                        nfe_step=32,seed=task["seed"],speed=1.,remove_silence=False,
                        show_info=lambda s:info.append(str(s)),progress=None)
                refs=list(Path(section).glob("*.wav"))
                if len(refs)!=1:raise RuntimeError("Unexpected F5 preprocessing outputs")
                prep_sha=sha(refs[0]);prep_len=float(sf.info(refs[0]).duration)
            finally:tempfile.tempdir=parent
        assert sr==24000 and wav.ndim==1 and len(wav)>0 and np.isfinite(wav).all()
        tmp=dest.with_suffix(".part.wav")
        sf.write(tmp,wav,sr,subtype="PCM_16")
        tmp.replace(dest)
        debug=capture.getvalue().splitlines()
        return dict(**task,started=begin,seconds=time.perf_counter()-start,ended=now(),
                    file=dest.relative_to(base).as_posix(),sha256=sha(dest),sample_rate=sr,frames=len(wav),
                    duration=len(wav)/sr,peak=float(np.max(np.abs(wav))),clipped=int((np.abs(wav)>=1.).sum()),
                    preprocessed_sha256=prep_sha,preprocessed_seconds=prep_len,
                    clipped_prompt=any("clipping short" in k for k in debug),
                    generation_batches=sum(k.startswith("gen_text ") for k in debug),messages=info)

class Reader:
    def __init__(self,dev,threads):
        from studio.replica import Replica
        from vmkit.model import VoiceMark
        self.origin=VoiceMark(ASSETS,dev,threads)
        self.net=Replica(self.origin)
        self.spec=dict(revision=self.origin.lock["revision"],components=code_fingerprint(),
                  reader=sha(ROOT/"studio/replica.py"),matcher=sha(ROOT/"studio/decision.py"),
                  loader="first channel, torchaudio 24 kHz to 16 kHz, no cropping",
                  weights={v["path"]:v["sha256"] for v in self.origin.lock["files"] if v["path"].endswith((".pth",".pt"))})
    def detect(self,base,audio):
        # No truth, seed or reference waveform is passed to the detection function.
        import soundfile as sf,numpy as np,torch,torchaudio
        f=base/audio
        begin=now()
        start=time.perf_counter()
        x,sr=sf.read(f,dtype="float32",always_2d=True)
        assert sr==24000 and x.shape[1]==1 and len(x)>0 and np.isfinite(x).all()
        y=torchaudio.functional.resample(torch.from_numpy(x[:,0]),sr,16000).numpy()
        y=np.ascontiguousarray(y)
        tags=[]
        if len(y)<8000:tags.append("short")
        if float(np.mean(y*y))<1e-10:tags.append("silent")
        if len(y)>16000*30:tags.append("long")
        sc,pred,frames,_=self.net.decode(y)
        validate_bits(pred)
        assert 0<=sc<=1
        return dict(started=begin,ended=now(),seconds=time.perf_counter()-start,score=sc,pred=pred,
                    frames=len(frames),samples_16k=len(y),flags=tags)

def track(row):
    return row["id"]+"_"+row["kind"]

def verify_wave(base,job,row):
    assert all(row[k]==v for k,v in job.items())
    assert row["file"]=="audio/"+track(job)+".wav" and row["sha256"]==sha(base/row["file"])
    assert row["sample_rate"]==24000 and row["frames"]>0 and row["duration"]==row["frames"]/24000
    assert row["seconds"]>=0 and row["generation_batches"]>0
    with wave.open(str(base/row["file"])) as wf:
        assert wf.getsampwidth()==2 and wf.getnchannels()==1 and wf.getframerate()==24000 and wf.getnframes()==row["frames"]

def verify_read(job,clip,row):
    assert all(row[k]==job[k] for k in ("id","kind","corpus","index","speaker"))
    assert row["sha256"]==clip["sha256"] and row["file"]==clip["file"]
    validate_bits(row["pred"])
    assert row["frames"]>0 and math.isfinite(row["score"]) and 0<=row["score"]<=1 and row["seconds"]>=0
    assert row["samples_16k"]==math.ceil(clip["frames"]*2/3)

def prior(base):
    marker=read(base/"complete.json")
    assert sha(base/"protocol.json")==marker["protocol_sha256"]
    assert sha(base/"results.jsonl")==marker["table_sha256"]
    rows=read_jsonl(base/"results.jsonl")
    assert len(rows)==marker["count"]
    return rows,marker["table_sha256"]

def run(a,model,dev,name):
    synth=a.stage=="synth"
    jobs,h=plans(name,a.trials,a.limit)
    here=a.out/name
    base=here/"synth"
    home=here/a.stage
    origin=home/"protocol.json"
    upstream=None
    if not synth:
        audio,upstream=prior(base)
        assert len(audio)==len(jobs)
    srcs=[Path(__file__).resolve(),ROOT/"lab/trial.py",ROOT/"studio/environment.py",ROOT/"lab/scale_plan.json",ROOT/"lab"/(name+".jsonl")]
    if name in NEW:srcs.extend((ROOT/"lab/clone_text.py",ROOT/"lab/clone_text.jsonl"))
    spec=dict(version=1,name=name,stage=a.stage,direct_reference=h,source_table=upstream,
              count=len(jobs),environment=actual(dev),settings=model.spec,
              files={p.relative_to(ROOT).as_posix():sha(p) for p in srcs})
    if origin.exists():
        if not a.resume or read(origin)!=spec:raise ValueError(f"Changed settings for {name} or existing output")
    else:dump(origin,spec)
    start=now();t0=time.perf_counter();fresh=0
    print(start,name,a.stage,len(jobs),dev,flush=True)
    rows=[]
    for i,job in enumerate(jobs):
        if (a.out/"PAUSE").is_file():raise SystemExit(75)
        meta=home/"rows"/(track(job)+".json")
        if not synth:verify_wave(base,job,audio[i])
        if meta.exists():
            if not a.resume:raise ValueError("Resume switch required")
            result=read(meta)
        else:
            if synth:
                result=model.generate(a.trials/name,base,job)
            else:
                signal=audio[i]
                result=model.detect(base,signal["file"])
                for key in ("id","index","corpus","speaker","kind","file","sha256"):
                    result[key]=signal[key]
            dump(meta,result)
            fresh+=1
            if fresh in (1,2,5,10) or fresh%25==0 or i+1==len(jobs):
                print(now(),name,a.stage,i+1,len(jobs),track(job),round(time.perf_counter()-t0,2),"s for",fresh,flush=True)
            if a.max_new is not None:
                a.max_new-=1
                if not a.max_new and i+1<len(jobs):
                    print("Segment complete. Use --resume to continue.",flush=True)
                    raise SystemExit(75)
        if synth:verify_wave(base,job,result)
        else:verify_read(job,audio[i],result)
        rows.append(result)
    for job,row in zip(jobs,rows):
        assert read(home/"rows"/(track(job)+".json"))==row
    complete=home/"complete.json";table=home/"results.jsonl"
    if complete.exists():
        assert prior(home)[0]==rows
    else:
        tmp=table.with_suffix(".part")
        with tmp.open("w",encoding="utf-8",newline="\n") as f:
            for x in rows:print(json.dumps(x,ensure_ascii=False,separators=(",",":"),allow_nan=False),file=f)
        tmp.replace(table)
        dump(complete,dict(count=len(rows),protocol_sha256=sha(origin),table_sha256=sha(table),
                           invocation_started=start,invocation_count=fresh,ended=now()))
    print(now(),"Complete",name,a.stage,len(rows),sha(table),flush=True)

def main():
    if not __debug__:raise SystemExit("Please disable -O")
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("stage",choices=("synth","read"))
    ap.add_argument("sets",nargs="+",choices=ALL)
    ap.add_argument("--trials",type=Path,default=ROOT/"records/trials")
    ap.add_argument("--out",type=Path,required=True)
    ap.add_argument("--device",choices=("cpu","cuda","auto"),default="auto")
    ap.add_argument("--threads",type=int,default=2)
    ap.add_argument("--limit",type=int,help="Restrict the protocol to this many utterances per set")
    ap.add_argument("--max-new",type=int,help="Stop cleanly after a block of records without changing the protocol")
    ap.add_argument("--resume",action="store_true")
    a=ap.parse_args()
    a.trials=a.trials.resolve()
    a.out=a.out.resolve()
    if (a.limit is not None and a.limit<1) or (a.max_new is not None and a.max_new<1) or not 1<=a.threads<=32:
        ap.error("Invalid batch or thread count")
    if any((x/"FROZEN.json").is_file() for x in (a.out,*a.out.parents)):
        ap.error("Choose a separate unsealed output")
    if (a.out/"PAUSE").exists():raise SystemExit(75)
    with tempfile.TemporaryDirectory(prefix="vm-scale-") as tmp:
        dev=configure(Path(tmp),a.device,a.threads) if a.stage=="synth" else setup(a.device,a.threads)
        model=Synth(dev) if a.stage=="synth" else Reader(dev,a.threads)
        print(actual(dev),flush=True)
        for name in a.sets:
            if a.max_new==0:raise SystemExit(75)
            run(a,model,dev,name)

if __name__=="__main__":main()
