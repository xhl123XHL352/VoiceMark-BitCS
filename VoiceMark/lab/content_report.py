"""Aggregate the independent content checks; no audio is excluded by ASR performance."""
from pathlib import Path
from collections import defaultdict,Counter
import math,statistics,sys,json
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"core")]
from lab.content import inputs,prior,validate,lang_of,WEIGHTS,CAMP,MODEL,EXT,ALL,STEPS,sources,distance
from lab.scale import track
from lab.trial import read,DIRECT
from tools.restore import checksum as sha

def mapping():
    path=ROOT/"third_party/OpenCC/TSCharacters.txt"
    assert sha(path)=="6b5a0a799bea2bb22c001f635eaa3fc2904310f0c08addbff275477a80ecf09a"
    m={a:b.split()[0] for a,b in (line.split("\t") for line in path.read_text(encoding="utf8").splitlines())}
    assert len(m)==4113
    return str.maketrans(m)

def load(build,name,step,first_round=False):
    root=build.root
    v2=step=="generated" and not first_round
    from lab.content_v2 import inputs as inputs2,sources as sources2
    base=root/"uppercase" if first_round else root
    folder=base/"content"/name/step
    records,_=prior(folder)
    origin,jobs,table=(inputs2 if v2 else inputs)(name,root/"trials",base/"scale",step)
    protocol=read(folder/"protocol.json")
    assert len(records)==len(jobs)==protocol["count"] and protocol["step"]==step and protocol["corpus"]==name
    assert protocol["version"]==(2 if v2 else 1)
    assert protocol["source_table"]==table and protocol["code"]==(sources2 if v2 else sources)()
    s=protocol["settings"]
    lang=lang_of(name)
    assert s["language"]==lang and s["whisper"]=="20240930" and s["camp"]==MODEL
    assert (s["model"],s["weights"])==WEIGHTS[lang] and s["device"]==protocol["environment"]["device"]
    assert s["asr"]==dict(task="transcribe",temperature=0.,fp16=False,condition_on_previous_text=False)
    if build.full:
        assert sha(EXT/s["model"])==s["weights"] and sha(CAMP)==s["camp"]
        assert len(list((folder/"rows").glob("*.json")))==len(jobs)
    for job,result in zip(jobs,records):
        validate(job,result)
        if build.full:
            assert read(folder/"rows"/(track(job)+".json"))==result
            assert sha(origin/job["file"])==result["sha256"]
    return records,protocol

def unit(v):
    mag=math.sqrt(sum(x*x for x in v))
    assert mag>0
    return [x/mag for x in v]

def cosine(x,y):
    return sum(a*b for a,b in zip(x,y))

class Gallery:
    def __init__(self,raw):
        self.items={u["id"]:u for u in raw}
        assert len(self.items)==len(raw)
        self.known=all(r["speaker"] is not None for r in raw)
        if not self.known:
            assert all(v["speaker"] is None and v["corpus"]=="mandarin" for v in raw)
            self.size=None
            return
        by_person=defaultdict(list)
        for r in raw:by_person[r["speaker"]].append(r["vector"])
        assert all(len(x)>1 for x in by_person.values())
        self.size=len(by_person)
        self.sums={k:list(map(sum,zip(*v))) for k,v in by_person.items()}
        self.centers={k:unit(x) for k,x in self.sums.items()}

    def match(self,item):
        ref=self.items[item["id"]]
        assert ref["speaker"]==item["speaker"]
        x=item["vector"]
        raw=ref["vector"]
        out=dict(camp_cosine=cosine(x,raw) if item["kind"]!="source" else None,
                 camp_hit=None,camp_target=None,camp_other=None,camp_nearest=None,camp_size=self.size)
        if self.known:
            sp=item["speaker"]
            # Exclude this utterance, including its unwatermarked version, from enrollment.
            own=cosine(x,unit([a-b for a,b in zip(self.sums[sp],raw)]))
            others=[(cosine(x,v),k) for k,v in self.centers.items() if k!=sp]
            best=max(v for v,k in others)
            nearest=[k for v,k in [*others,(own,sp)] if v==max(own,best)]
            out.update(camp_hit=own>best,camp_target=own,camp_other=best,
                       camp_nearest=nearest[0] if len(nearest)==1 else None)
        return out

def info(v,m,bank):
    zh=v["corpus"]=="mandarin"
    extra=None
    if zh:
        summary=distance(v["text"].translate(m),v["transcript"].translate(m),"zh")
        assert summary["units"]==v["units"]
        extra=summary["edits"]
    return dict(asr=v["transcript"],asr_ref=v["text"],asr_metric="CER" if zh else "WER",
                asr_edits=v["edits"],asr_units=v["units"],asr_hyp=v["recognized"],
                asr_folded=extra,**bank.match(v))

def aggregate(name,kind,rows):
    n=len(rows)
    edits=sum(v["asr_edits"] for v in rows)
    units=sum(v["asr_units"] for v in rows)
    similar=[r["camp_cosine"] for r in rows if r["camp_cosine"] is not None]
    hits=[r["camp_hit"] for r in rows if r["camp_hit"] is not None]
    simplified=[r["asr_folded"] for r in rows if r["asr_folded"] is not None]
    assert len(similar) in (0,n) and len(hits) in (0,n) and len(simplified) in (0,n)
    assert len({r["id"] for r in rows})==n
    return dict(corpus=name,kind=kind,n=n,metric=rows[0]["asr_metric"],units=units,edits=edits,
                rate=edits/units,exact=sum(r["asr_edits"]==0 for r in rows),empty=sum(r["asr_hyp"]==0 for r in rows),
                folded_edits=sum(simplified) if simplified else None,folded_cer=sum(simplified)/units if simplified else None,
                cosine=statistics.fmean(similar) if similar else None,
                speakers=rows[0]["camp_size"],top1=sum(hits) if hits else None)

def compile_content(build):
    from lab.summarize import to_csv
    src={}
    for row in build.rows:
        if row["bucket"] in ("direct","open") and row["chain"]=="raw" and row["kind"]=="clean":
            src[row["id"],"source"]=row
        elif row["bucket"]=="expanded":src[row["id"],row["kind"]]=row
    m=mapping()
    details=[];groups=[];env={}
    for name in ALL:
        root=build.root/"content"/name
        if not build.need(root/"source/complete.json"):continue
        bank=None
        for stage in STEPS:
            if stage=="generated" and not build.need(build.root/"scale"/name/"read/complete.json"):continue
            if not build.need(root/stage/"complete.json"):continue
            records,meta=load(build,name,stage)
            env[name+"/"+stage]=dict(environment=meta["environment"],settings=meta["settings"])
            if stage=="source":bank=Gallery(records)
            by_kind=defaultdict(list)
            for entry in records:
                kind=entry["kind"];key=(entry["id"],kind)
                r=src[key]
                assert r["sha256"]==entry["sha256"] and r["corpus"]==name
                assert r["speaker"]==entry["speaker"]
                if stage=="generated":assert r["target"]==entry["text"]
                item=info(entry,m,bank)
                assert "asr_metric" not in r
                r.update(item)
                row=dict(row=r["row"],corpus=name,id=r["id"],speaker=r["speaker"],kind=kind,sha256=r["sha256"],
                         **item,asr_time=entry["started"],measurement_seconds=entry["seconds"])
                details.append(row);by_kind[kind].append(row)
            for k,values in by_kind.items():groups.append(aggregate(name,k,values))
    if not details:return
    if not build.partial:
        assert len(details)==17520 and len(groups)==18
        assert sum(r["kind"]=="source" for r in details)==5530 and len(env)==10
    build.meta["content"]=dict(count=len(details),groups=groups,models=env)
    to_csv(build.out/"content.csv",groups)
    to_csv(build.out/"content-observations.csv",details)
