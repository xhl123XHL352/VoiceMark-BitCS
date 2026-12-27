"""Replay every clipped reference pair, changing only the supplied reference transcript."""
import argparse, contextlib, io, re, shutil, sys, tempfile, time, wave
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"core")]
from lab.trial import read, now, sha
from lab.scale import EXT, F5, Synth, Reader, configure, actual, track, prior
from lab.scale_v2 import plans
from lab.content import Checker, WEIGHTS, WHISPER, sources, write_table, tokens
from lab.second_asr import recognize, valid, PARAMS
from lab import factor
from vmkit.common import dump

PLAN=ROOT/"lab/reference_plan.json"
STAGES=tuple(read(PLAN)["stages"])
CORPORA=("libri","vctk")

def code():
    files=("lab/reference_plan.json","lab/reference_alignment.py","lab/reference_run.py",
           "lab/scale_v2.py","lab/second_asr.py","lab/second_asr_plan.json",
           "lab/factor.py","studio/replica.py","core/sentence_case.py")
    return dict(sources(),**{p:sha(ROOT/p) for p in files})

def prefix(original,heard,clipped):
    """Choose an original word boundary using only the retained-prompt transcription."""
    words=tokens(original,"en")
    hyp=tokens(heard,"en")
    ends=[m.end() for m in re.finditer(r"[a-zA-Z0-9]+(?:['’]+[a-zA-Z0-9]+)*",original)]
    assert words and len(ends)==len(words),original
    costs=list(range(len(hyp)+1))
    penalties=[]
    for i,w in enumerate(words,1):
        curr=[i]
        for j,z in enumerate(hyp,1):
            curr.append(min(curr[-1]+1,costs[j]+1,costs[j-1]+int(w!=z)))
        penalties.append(curr[-1])
        costs=curr
    n=len(words)
    k=min(range(1,n+1),key=lambda j:(penalties[j-1],-j)) if hyp and clipped else n
    text=original if k==n else original[:ends[k-1]]+"."
    assert tokens(text,"en")==words[:k]
    return dict(ref_text=text,original_words=n,kept_words=k,heard_words=len(hyp),
                full_cost=penalties[-1],prefix_cost=penalties[k-1])

def jobs(root):
    queue=[];digests={}
    for name in CORPORA:
        tasks,raw=plans(name,root/"trials",None)
        clips,source=prior(root/"scale"/name/"synth")
        digests[name]=dict(trial=raw,synth=source)
        assert len(tasks)==len(clips) and len(clips)%2==0
        for i in range(0,len(tasks),2):
            pair=clips[i:i+2]
            if not any(r["clipped_prompt"] for r in pair):continue
            assert [r["kind"] for r in pair]==["clean","marked"]
            assert all(pair[0][key]==pair[1][key] for key in ("speaker","id","seed","ref_text","target_id","target_text"))
            for task,clip in zip(tasks[i:i+2],pair):
                assert all(clip[k]==v for k,v in task.items())
                queue.append(dict(task,condition="prefix",original_ref=task["ref_text"],
                       pre_sha256=clip["preprocessed_sha256"],pre_seconds=clip["preprocessed_seconds"],
                       cropped=clip["clipped_prompt"],baseline=clip["sha256"]))
    assert queue and len({track(q) for q in queue})==len(queue)
    return queue,digests

def identity(t):
    return {k:t[k] for k in ("id","kind","corpus","index","speaker","condition","prompt_sha256")}

def prep(task,home,root,net):
    from f5_tts.infer.utils_infer import preprocess_ref_audio_text
    start=now();begin=time.perf_counter()
    src=root/"trials"/task["corpus"]/task["prompt"]
    assert sha(src)==task["prompt_sha256"]
    messages=[]
    with contextlib.redirect_stdout(io.StringIO()):
        tmp,_=preprocess_ref_audio_text(str(src),task["ref_text"],show_info=messages.append)
    tmp=Path(tmp)
    assert tmp.resolve().is_relative_to(Path(tempfile.gettempdir()).resolve())
    assert any("clipping short" in m for m in messages)==task["cropped"]
    assert sha(tmp)==task["pre_sha256"],track(task)
    file="audio/"+track(task)+".wav"
    p=home/file
    p.parent.mkdir(exist_ok=True,parents=True)
    if p.exists():assert sha(p)==task["pre_sha256"]
    else:
        partial=p.with_suffix(".partial")
        shutil.copyfile(tmp,partial)
        partial.replace(p)
    tmp.unlink()
    observed=recognize(net,p)
    correction=prefix(task["ref_text"],observed["transcript"],task["cropped"])
    return dict(identity(task),file=file,sha256=sha(p),**observed,**correction,
        cropped=task["cropped"],started=start,ended=now(),seconds=time.perf_counter()-begin)

def check(step,task,clip,row,home,full):
    if step=="align":
        fields=dict(identity(task),file="audio/"+track(task)+".wav",sha256=task["pre_sha256"],cropped=task["cropped"])
        valid(row,fields)
        assert row["frames"]/row["sample_rate"]==task["pre_seconds"]
        assert all(row[k]==v for k,v in prefix(task["original_ref"],row["transcript"],task["cropped"]).items())
        if full:
            path=home/"align"/row["file"]
            assert sha(path)==row["sha256"]
            with wave.open(str(path)) as wav:
                assert wav.getnchannels()==1 and wav.getnframes()==row["frames"] and wav.getframerate()==row["sample_rate"]
    elif step=="second":
        valid(row,factor.reader_task(task,clip))
        assert row["frames"]==clip["frames"] and row["sample_rate"]==24000
    else:
        factor.check(step,task,clip,row,home/"synth",full)
        if step=="synth":
            assert (row["preprocessed_sha256"],row["preprocessed_seconds"],row["clipped_prompt"])==(
                    task["pre_sha256"],task["pre_seconds"],task["cropped"])
            assert row["generation_batches"]>=1 and row["seed"]==task["seed"]

def prepare_inputs(root,step,full):
    items,links=jobs(root)
    home=root/"reference"
    clips=[None]*len(items)
    if step!="align":
        prefix_rows,links["align"]=prior(home/"align")
        assert len(items)==len(prefix_rows)
        for item,row in zip(items,prefix_rows):
            check("align",item,None,row,home,full)
            item["ref_text"]=row["ref_text"]
    if step not in ("align","synth"):
        clips,links["synth"]=prior(home/"synth")
        assert len(clips)==len(items)
        for item,row in zip(items,clips):
            check("synth",item,None,row,home,full)
    return items,links,clips

def model(step,dev,threads):
    if step in ("align","second"):
        import whisper
        assert whisper.__version__=="20240930" and Path(whisper.__file__).resolve().is_relative_to(WHISPER)
        filename,h=WEIGHTS["en" if step=="align" else "zh"]
        assert sha(EXT/filename)==h
        params=dict(name=filename,weights=h,whisper=whisper.__version__,decode=PARAMS,
                    preprocessor=sha(F5/"infer/utils_infer.py") if step=="align" else None)
        return whisper.load_model(str(EXT/filename),device=dev).eval(),params
    if step=="speech":
        net=Checker(dev,threads)
        net.configure("en")
        return net,net.cfg
    net=Synth(dev) if step=="synth" else Reader(dev,threads)
    return net,net.spec

def measure(step,task,clip,home,root,net):
    if step=="align":return prep(task,home/"align",root,net)
    if step=="second":
        p=home/"synth"/clip["file"]
        assert sha(p)==clip["sha256"]
        start=now();begin=time.perf_counter()
        data=recognize(net,p)
        return dict(factor.reader_task(task,clip),**data,started=start,ended=now(),seconds=time.perf_counter()-begin)
    return factor.measure(step,task,clip,home/"synth",root,net)

def run(root,step,dev,threads,resume):
    home=root/"reference";folder=home/step
    tasks,links,clips=prepare_inputs(root,step,True)
    net,spec=model(step,dev,threads)
    meta=dict(stage=step,version=1,code=code(),count=len(tasks),sources=links,
              settings=spec,environment=actual(dev))
    proto=folder/"protocol.json"
    if proto.exists():
        if not resume or read(proto)!=meta:raise ValueError("Different protocol or missing --resume")
    else:dump(proto,meta)
    start=now();begin=time.perf_counter();output=[];fresh=0
    for i,(task,clip) in enumerate(zip(tasks,clips),1):
        if (home/"PAUSE").exists():raise SystemExit(75)
        dest=folder/"rows"/(track(task)+".json")
        if not dest.exists():
            value=measure(step,task,clip,home,root,net)
            check(step,task,clip,value,home,True)
            dump(dest,value)
            fresh+=1
        row=read(dest)
        check(step,task,clip,row,home,True)
        output.append(row)
        if fresh in (1,5,10) or i%25==0 or i==len(tasks):
            print(now(),step,i,len(tasks),track(task),"new",fresh,round(time.perf_counter()-begin,2),"s",flush=True)
    write_table(folder,output,start)
    print(now(),"Complete",step,len(output),prior(folder)[1],flush=True)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage",choices=STAGES)
    p.add_argument("--records",required=True,type=Path)
    p.add_argument("--threads",type=int,default=2)
    p.add_argument("--device",choices=("auto","cpu","cuda"),default="auto")
    p.add_argument("--resume",action="store_true")
    a=p.parse_args()
    root=a.records.resolve()
    if (not __debug__ or not 1<=a.threads<=16 or
        any((f/"FROZEN.json").exists() for f in (root/"reference",root,*root.parents))):
        p.error("Use a new working tree with normal Python and 1-16 threads.")
    with tempfile.TemporaryDirectory(prefix="vm-reference-") as tmp:
        sys.path.insert(0,str(WHISPER))
        dev=configure(Path(tmp),a.device,a.threads)
        run(root,a.stage,dev,a.threads,a.resume)
