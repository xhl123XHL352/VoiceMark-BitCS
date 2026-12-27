"""Pair the retained all-caps F5 run with the sentence-format rerun.

Never adds the first run to the primary sample or to the matched enrollment
experiment. Both protocols use the very same input recordings and ASR settings.
"""
from collections import defaultdict
import math,random
from lab.trial import read
from lab.scale import plans,track,prior,verify_read,verify_wave
from lab.scale_report import validate_proof
from lab.content import tokens
from lab.content_report import load,Gallery
from lab.statistics_vm import match_row

EN=("dev-clean","dev-other")
KINDS=("clean","unknown","registered")

def old_rows(build,name):
    folder=build.root/"uppercase"/"scale"/name
    tasks,digest=plans(name,build.root/"trials",None)
    info=validate_proof(folder,digest,len(tasks),version=1)
    synth=prior(folder/"synth")[0]
    reader=prior(folder/"read")[0]
    heard,proto=load(build,name,"generated",first_round=True)
    assert len(tasks)==len(synth)==len(reader)==len(heard)
    gallery=Gallery(prior(build.root/"content"/name/"source")[0])
    assert gallery.known
    info.update(asr=proto["environment"],settings=proto["settings"])
    values=[]
    for job,clip,r,v in zip(tasks,synth,reader,heard):
        verify_read(job,clip,r)
        assert all(job[k]==clip[k] for k in job)
        assert v["text"]==job["target_text"] and v["sha256"]==r["sha256"]
        assert v["samples"]==r["samples_16k"] and track(v)==track(r)
        if build.full:
            verify_wave(folder/"synth",job,clip)
            for stage,row in [("synth",clip),("read",r)]:
                assert read(folder/stage/"rows"/(track(job)+".json"))==row
        match=gallery.match(v)
        f=folder/"synth"/r["file"]
        values.append(dict(job=job,processed=clip["preprocessed_sha256"],file=f.relative_to(build.root).as_posix(),
                        wave=v["sha256"],pred=r["pred"],score=r["score"],ref_text=job["ref_text"],target=job["target_text"],
                        duration=clip["duration"],batches=clip["generation_batches"],flags=",".join(r["flags"]),
                        time=clip["started"],item_seconds=clip["seconds"],read_seconds=r["seconds"],
                        asr=v["transcript"],units=v["units"],edits=v["edits"],hyp=v["recognized"],
                        cosine=match["camp_cosine"],speaker_hit=match["camp_hit"]))
    return values,info

def attach(build,name,records):
    old,info=old_rows(build,name)
    now=build.root/"scale"/name
    prev=build.root/"uppercase/scale"/name
    for step in ("synth","read"):
        a=read(prev/step/"protocol.json")
        b=read(now/step/"protocol.json")
        for prop in ("environment","settings","direct_reference","count"):
            assert a[prop]==b[prop],(name,step,prop)
    other=read(build.root/"content"/name/"generated/protocol.json")
    assert info["settings"]==other["settings"] and info["asr"]==other["environment"]
    audio=prior(now/"synth")[0]
    assert len(old)==len(records)==len(audio)
    for v,r,clip in zip(old,records,audio):
        before=v.pop("job")
        # VoiceMark inputs, processed prompts, words and randomization are controlled.
        assert v.pop("processed")==clip["preprocessed_sha256"]
        for key in before:
            if key in ("ref_text","target_text"):
                assert tokens(before[key],"en")==tokens(clip[key],"en") and before[key]!=clip[key]
            else:assert before[key]==clip[key],key
        assert clip["sha256"]==r["sha256"] and v["units"]==r["asr_units"]
        assert track(before)==track(r)
        match=dict(score=v["score"],pred=v["pred"],kind=r["kind"],truth=r["truth"])
        match_row(match)
        v.update((k,match[k]) for k in ("old","new","previous","result"))
        r.update(("upper_"+k,u) for k,u in v.items())
    return info

def view(r,first):
    if first:
        edits,speaker,cosine=r["upper_edits"],r["upper_speaker_hit"],r["upper_cosine"]
        pred,score,outcome,demo=r["upper_pred"],r["upper_score"],r["upper_result"],r["upper_previous"]
    else:
        edits,speaker,cosine=r["asr_edits"],r["camp_hit"],r["camp_cosine"]
        pred,score,outcome,demo=r["pred"],r["score"],r["result"],r["previous"]
    yes=r["truth"] is not None
    errors=(int(r["truth"],2)^int(pred,2)).bit_count() if yes else None
    over=score>=.01
    good=edits==0 and speaker
    return dict(edits=edits,exact_text=edits==0,cosine=cosine,speaker=speaker,proxy=good,
                gate=over,errors=errors,exact_word=errors==0 if yes else None,
                recovered=over and errors==0 if yes else None,joint=good and over and errors==0 if yes else None,
                demo_wrong=demo=="wrong",demo_hit=demo=="hit",wrong=outcome=="wrong",hit=outcome=="hit",
                reject=outcome=="reject")

def interval(items):
    # Paired block bootstrap. Divide edits by words, other outcomes by utterances.
    groups=defaultdict(list)
    for person,units,before,after in items:groups[person].append((units,before,after))
    columns=["edits","proxy"]
    if items[0][2]["joint"] is not None:columns+=["recovered","joint"]
    values=[]
    for person,rows in sorted(groups.items()):
        v=[sum(int(b[k])-int(a[k]) for n,a,b in rows) for k in columns]
        values.append((len(rows),sum(n for n,_,_ in rows),*v))
    rng=random.Random(2025)
    levels=[[] for _ in columns]
    for _ in range(5000):
        chosen=rng.choices(values,k=len(values))
        n,count,*changes=map(sum,zip(*chosen))
        for i,delta in enumerate(changes):levels[i].append(delta/(count if i==0 else n))
    stats={}
    for key,hist in zip(columns,levels):
        hist.sort()
        label="wer" if key=="edits" else key
        stats[label+"_low"]=hist[124]
        stats[label+"_high"]=hist[4874]
    return stats

def summarize(name,kind,rows):
    assert len({r["id"] for r in rows})==len(rows) and {r["kind"] for r in rows}=={kind}
    n=len(rows)
    units=sum(r["asr_units"] for r in rows)
    values=[(r["speaker"],r["asr_units"],view(r,True),view(r,False)) for r in rows]
    out=dict(corpus=name,kind=kind,n=n,speakers=len({r["speaker"] for r in rows}),units=units)
    for key,col in (("upper_",2),("sentence_",3)):
        v=[x[col] for x in values]
        for k in v[0]:
            s=[r[k] for r in v]
            if k=="cosine":out[key+k]=math.fsum(s)/n
            else:out[key+k]=None if s[0] is None else sum(s)
        out[key+"wer"]=out[key+"edits"]/units
    out.update(interval(values))
    out["edits_down"]=sum(a["edits"]>b["edits"] for p,u,a,b in values)
    out["edits_up"]=sum(a["edits"]<b["edits"] for p,u,a,b in values)
    out["pred_changed"]=sum(r["pred"]!=r["upper_pred"] for r in rows)
    out["same_digest"]=sum(r["sha256"]==r["upper_wave"] for r in rows)
    return out

def compile_format(build):
    from lab.summarize import to_csv
    allrows=[];suites={}
    for name in EN:
        required=[build.root/"uppercase/scale"/name/"read/complete.json",
                  build.root/"uppercase/content"/name/"generated/complete.json",
                  build.root/"scale"/name/"read/complete.json",build.root/"content"/name/"generated/complete.json"]
        if not all(build.need(x) for x in required):continue
        rows=[r for r in build.rows if r["bucket"]=="expanded" and r["corpus"]==name]
        suites[name]=attach(build,name,rows)
        allrows.extend(rows)
    if not allrows:return
    if not build.partial:assert len(allrows)==2190
    stats=[]
    for name in (["dev"] if len(suites)==2 else [])+list(suites):
        for kind in KINDS:
            stats.append(summarize(name,kind,[v for v in allrows if v["kind"]==kind and name in ("dev",v["corpus"])]))
    build.meta["format_check"]=dict(comparisons=len(allrows),groups=stats,protocols=suites,replicates=5000)
    to_csv(build.out/"f5-text-effect.csv",stats)

def write_format_pairs(build):
    # Both waveform passes must be attached before exporting the complete comparison.
    from lab.summarize import to_csv
    allrows=[r for name in EN for r in build.rows if r["corpus"]==name and "upper_wave" in r]
    if not allrows:return
    assert len(allrows)==build.meta["format_check"]["comparisons"]
    cols=("row","id","speaker","corpus","kind","seed","truth","prompt_row","prompt","sha256","file","duration","pred",
          "score","previous","result","ref_text","target_id","target","asr","asr_units","asr_edits","asr_hyp",
          "camp_cosine","camp_hit","recovered","recovered_and_checked","time","item_seconds","read_seconds")
    def literal(value):
        return "'"+value if isinstance(value,str) and value.startswith(("=","+","-","@","\t","\r")) else value
    to_csv(build.out/"f5-text-pairs.csv",[{k:literal(v) for k,v in r.items()
                   if k in cols or k.startswith(("upper_","alt_"))} for r in allrows])
