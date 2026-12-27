"""Assemble the clipped-reference follow-up without replacing any main experiment rows."""
from collections import Counter,defaultdict
import json, random, statistics, math
from lab.reference_alignment import (CORPORA,STAGES,ROOT,PLAN,read,sha,prior,jobs,code,
    track,check,PARAMS,WEIGHTS,EXT,F5)
from lab.content_report import Gallery
from lab.content import distance,MODEL
from vmkit.common import read_jsonl

DETAIL="f5-reference-records.jsonl"
COUNTS="f5-reference-counts.csv"
OVERVIEW="f5-reference-overview.csv"
INTERVALS="f5-reference-intervals.csv"
TABLES=(DETAIL,DETAIL.replace(".jsonl",".csv"),COUNTS,OVERVIEW,INTERVALS)
KINDS=("clean","marked")

def history(home,total):
    runs=read_jsonl(home/"logs/history.jsonl")
    current=Counter()
    completed=set()
    lognames=set()
    for rec in runs:
        name=rec["stage"]
        assert name in STAGES and name not in completed
        assert rec["before"]==current[name] and current[name]<=rec["after"]<=total
        assert rec["started"]<=rec["ended"] and rec["seconds"]>0
        assert rec["worker"]==sha(ROOT/"lab/reference_alignment.py") and rec["runner"]==sha(ROOT/"lab/reference_run.py")
        loc=home/"logs"/rec["log"]
        assert loc.parent==home/"logs" and loc.name not in lognames and sha(loc)==rec["sha256"]
        lognames.add(loc.name)
        assert rec["command"][4].replace(chr(92),"/")=="{PROJECT}/lab/reference_alignment.py"
        cmd=rec["command"]
        assert cmd[:4]==["-B","-X","utf8","-u"] and cmd[5:9]==[name,"--records","{RECORDS}","--device"]
        assert cmd[9] in ("auto","cuda","cpu") and cmd[10]=="--threads" and 1<=int(cmd[11])<=16
        assert cmd[12:] in ([],["--resume"])
        current[name]=rec["after"]
        if rec["exit"]==0:
            assert rec["after"]==total
            protocol=read(home/name/"protocol.json")
            env=protocol["environment"]
            assert cmd[9] in ("auto",env["device"]) and int(cmd[11])==env["threads"]
            assert ("Complete "+name+" "+str(total)+" "+read(home/name/"complete.json")["table_sha256"]) in loc.read_text(encoding="utf8")
            completed.add(name)
    assert completed==set(STAGES) and {p.name for p in (home/"logs").glob("*.txt")}==lognames
    return dict(segments=len(runs),paused=sum(r["exit"]==75 for r in runs),failed=sum(r["exit"] not in (0,75) for r in runs),
                history_sha256=sha(home/"logs/history.jsonl"))

def verify_settings(stage,p):
    assert p["stage"]==stage and p["version"]==1
    cfg=p["settings"]
    device=p["environment"]["device"]
    assert device in ("cpu","cuda")
    if stage in ("align","second"):
        name,h=WEIGHTS["en" if stage=="align" else "zh"]
        assert cfg["name"]==name and cfg["weights"]==h==sha(EXT/name)
        assert cfg["decode"]==PARAMS and cfg["whisper"]=="20240930"
        if stage=="align":assert cfg["preprocessor"]==sha(F5/"infer/utils_infer.py")
    elif stage=="synth":
        assert cfg["model"]=="F5TTS_Base" and cfg["package"]=="1.1.4" and cfg["nfe_step"]==32
        assert cfg["speed"]==1 and cfg["cfg_strength"]==2 and not cfg["remove_silence"]
        assert all(sha(ROOT/k)==h for k,h in cfg["inference"].items())
    elif stage=="speech":
        assert cfg["camp"]==MODEL and cfg["language"]=="en"
        assert (cfg["model"],cfg["weights"])==WEIGHTS["en"]
        assert dict(cfg["asr"],language="en")==PARAMS
    elif stage=="read":
        assert cfg["reader"]==sha(ROOT/"studio/replica.py")
        assert cfg["matcher"]==sha(ROOT/"studio/decision.py")

def load(root,full):
    home=root/"reference"
    todo,anchors=jobs(root)
    expected=code()
    records={};stamps={}
    for stage in STAGES:
        path=home/stage
        values,table=prior(path)
        p=read(path/"protocol.json")
        assert p["code"]==expected and p["sources"]==anchors
        verify_settings(stage,p)
        assert len(todo)==len(values)==p["count"]
        assert len(values)==len(list((path/"rows").glob("*.json")))
        for i,(task,r) in enumerate(zip(todo,values)):
            if full:assert read(path/"rows"/(track(task)+".json"))==r
            clip=records["synth"][i] if "synth" in records else None
            check(stage,task,clip,r,home,full)
            if stage=="align":task["ref_text"]=r["ref_text"]
        records[stage]=values
        if stage in ("align","synth"):anchors[stage]=table
        stamps[stage]=dict(complete_sha256=sha(path/"complete.json"),table_sha256=table,
                           protocol_sha256=sha(path/"protocol.json"),device=p["environment"]["device"])
    logs=history(home,len(todo))
    return todo,records,dict(stages=stamps,plan_sha256=sha(PLAN),**logs)

def build_records(root,rows,full):
    todo,records,evidence=load(root,full)
    lookup={(v["id"],v["kind"]):v for v in rows if v["bucket"]=="expanded" and v["family"]=="f5pair"}
    bank={name:Gallery(prior(root/"content"/name/"source")[0]) for name in CORPORA}
    out=[]
    for i,t in enumerate(todo):
        r=lookup[t["id"],t["kind"]]
        assert r["sha256"]==t["baseline"] and r["target"]==t["target_text"] and r["seed"]==t["seed"]
        assert r["prompt"]==t["prompt_sha256"] and r["ref_text"]==t["original_ref"]
        assert r["used_seconds"]==t["pre_seconds"] and r["clipped_prompt"]==t["cropped"]
        p=rows[r["prompt_row"]-1]
        assert p["sha256"]==r["prompt"] and p["truth"]==r["truth"] and p["id"]==r["id"]
        z,s,d,b,a=(records[k][i] for k in STAGES)
        m=bank[r["corpus"]].match(b)
        second=distance(t["target_text"],a["transcript"],"en")
        assert b["units"]==second["units"]==r["asr_units"]
        entry=dict(row=r["row"],corpus=r["corpus"],speaker=r["speaker"],id=t["id"],kind=t["kind"],
                seed=t["seed"],truth=r["truth"],prompt_row=p["row"],prompt_sha256=p["sha256"],prompt_file=p["file"],
                prompt_duration=p["duration"],original_ref=t["original_ref"],cropped=z["cropped"],prepared_file="reference/align/"+z["file"],
                prepared_sha256=z["sha256"],prepared_duration=t["pre_seconds"],prompt_asr=z["transcript"],
                ref_text=z["ref_text"],original_words=z["original_words"],kept_words=z["kept_words"],
                heard_words=z["heard_words"],full_cost=z["full_cost"],prefix_cost=z["prefix_cost"],
                target_id=t["target_id"],target=t["target_text"],units=r["asr_units"],
                base_file=r["file"],base_sha256=r["sha256"],base_duration=r["duration"],base_batches=r["batches"],
                base_peak=r["float_peak"],base_fullscale=r["fullscale_samples"],base_flags=r["flags"],
                base_pred=r["pred"],base_score=r["score"],base_asr=r["asr"],base_edits=r["asr_edits"],
                base_alt=r["alt_asr"],base_alt_edits=r["alt_edits"],base_cosine=r["camp_cosine"],base_speaker_hit=r["camp_hit"],
                aligned_file="reference/synth/"+s["file"],aligned_sha256=s["sha256"],aligned_duration=s["duration"],
                aligned_batches=s["generation_batches"],aligned_pred=d["pred"],aligned_score=d["score"],
                aligned_peak=s["peak"],aligned_fullscale=s["clipped"],aligned_flags=",".join(d["flags"]),
                aligned_asr=b["transcript"],aligned_edits=b["edits"],aligned_alt=a["transcript"],aligned_alt_edits=second["edits"],
                aligned_cosine=m["camp_cosine"],aligned_speaker_hit=m["camp_hit"])
        for key in ("base","aligned"):
            score=entry[key+"_score"]
            entry[key+"_above"]=score>=.01
            if r["truth"] is not None:
                pred=entry[key+"_pred"]
                entry[key+"_correct"]=sum(x==y for x,y in zip(pred,r["truth"]))
                entry[key+"_exact"]=pred==r["truth"]
                entry[key+"_recovered"]=score>=.01 and pred==r["truth"]
            else:
                for metric in ("correct","exact","recovered"):entry[key+"_"+metric]=None
        out.append(entry)
    return out,evidence

def primary_groups(rows):
    base=[r for r in rows if r.get("family")=="f5pair" and r["bucket"]=="expanded"]
    affected={r["id"] for r in base if r["clipped_prompt"]}
    groups=[]
    for corpus in CORPORA:
        for kind in KINDS:
            for include in (False,True):
                q=[v for v in base if v["corpus"]==corpus and v["kind"]==kind and (v["id"] in affected)==include]
                if not q:continue
                groups.append(dict(corpus=corpus,kind=kind,pair_clipped=include,n=len(q),
                    speakers=len({v["speaker"] for v in q}),units=sum(v["asr_units"] for v in q),
                    edits=sum(v["asr_edits"] for v in q),alt_edits=sum(v["alt_edits"] for v in q)))
    return groups

def counts(corpus,kind,rows):
    n=len(rows)
    assert n and len({v["id"] for v in rows})==n
    x=dict(corpus=corpus,kind=kind,n=n,speakers=len({(v["corpus"],v["speaker"]) for v in rows}),
           units=sum(v["units"] for v in rows),cropped=sum(v["cropped"] for v in rows),
           original_words=sum(v["original_words"] for v in rows),kept_words=sum(v["kept_words"] for v in rows),
           shortened=sum(v["kept_words"]<v["original_words"] for v in rows),
           fewer=sum(v["aligned_edits"]<v["base_edits"] for v in rows),more=sum(v["aligned_edits"]>v["base_edits"] for v in rows),
           equal_audio=sum(v["aligned_sha256"]==v["base_sha256"] for v in rows))
    unchanged=[v for v in rows if v["ref_text"]==v["original_ref"]]
    identical=[v for v in rows if v["aligned_sha256"]==v["base_sha256"]]
    assert len(unchanged)==n-x["shortened"]
    x.update(unchanged=len(unchanged),
        longer=sum(v["aligned_duration"]>v["base_duration"] for v in rows),
        shorter=sum(v["aligned_duration"]<v["base_duration"] for v in rows),
        changed_batches=sum(v["aligned_batches"]!=v["base_batches"] for v in rows),
        same_unchanged=sum(v["base_sha256"]==v["aligned_sha256"] for v in unchanged),
        same_changed=sum(v["ref_text"]!=v["original_ref"] for v in identical),
        different_read_on_same=sum(v["base_pred"]!=v["aligned_pred"] or v["base_above"]!=v["aligned_above"] for v in identical),
        different_asr_on_same=sum(v["base_asr"]!=v["aligned_asr"] or v["base_alt"]!=v["aligned_alt"] for v in identical))
    assert x["same_unchanged"]+x["same_changed"]==x["equal_audio"]
    for state in ("base","aligned"):
        for col in ("edits","alt_edits","above","correct","exact","recovered","speaker_hit"):
            key=state+"_"+col
            x[key]=sum(v[key] for v in rows) if rows[0][key] is not None else None
        for col in ("duration","cosine"):
            key=state+"_"+col
            x[key]=statistics.fmean(v[key] for v in rows)
        x[state+"_no_edits"]=sum(v[state+"_edits"]==0 for v in rows)
        x[state+"_long"]=sum(v[state+"_duration"]>30 for v in rows)
        x[state+"_max"]=max(v[state+"_duration"] for v in rows)
        x[state+"_peak_files"]=sum(v[state+"_fullscale"]>0 for v in rows)
        x[state+"_fullscale"]=sum(v[state+"_fullscale"] for v in rows)
    x["gained"]=sum(not v["base_recovered"] and v["aligned_recovered"] for v in rows) if kind=="marked" else None
    x["lost"]=sum(v["base_recovered"] and not v["aligned_recovered"] for v in rows) if kind=="marked" else None
    return x

def intervals(rows,kind):
    # Use identical cluster draws for the two arms, and a ratio of sums for WER.
    cfg=read(PLAN)["intervals"]
    metrics=["edits","alt_edits","cosine","speaker_hit","above"]
    if kind=="marked":metrics+=["exact","recovered"]
    people=defaultdict(list)
    for row in rows:people[(row["corpus"],row["speaker"])].append(row)
    bank=[]
    for key in sorted(people):
        group=people[key]
        bank.append([len(group),sum(r["units"] for r in group)]+[
             math.fsum(v["aligned_"+c]-v["base_"+c] for v in group) for c in metrics])
    n=len(bank)
    def rates(entries):
        total=list(map(math.fsum,zip(*entries)))
        return [total[i+2]/total[int(c in ("edits","alt_edits"))] for i,c in enumerate(metrics)]
    rand=random.Random(cfg["seed"])
    bags=[[] for _ in metrics]
    for _ in range(cfg["replicates"]):
        values=rates([bank[rand.randrange(n)] for __ in range(n)])
        for items,value in zip(bags,values):items.append(value)
    lo,hi=cfg["percentile_indices"]
    out=[]
    for items,name,delta in zip(bags,metrics,rates(bank)):
        items.sort()
        out.append(dict(corpus="all",kind=kind,metric=name,delta=delta,low=items[lo],high=items[hi],
                        speakers=n,replicates=cfg["replicates"],seed=cfg["seed"]))
    return out

def select_examples(records):
    marked=[v for v in records if v["kind"]=="marked"]
    clean={v["id"]:v for v in records if v["kind"]=="clean"}
    shift=lambda v:v["aligned_edits"]-v["base_edits"]
    ranks=lambda v:(shift(v),v["row"])
    examples={}
    def add(name,values):
        if values:examples[name]=values[0]["id"]
    add("fewer",sorted((v for v in marked if shift(v)<0),key=ranks))
    add("more",sorted((v for v in marked if shift(v)>0),key=lambda v:(-shift(v),v["row"])))
    add("lost",[v for v in marked if v["base_recovered"] and not v["aligned_recovered"]])
    add("gained",[v for v in marked if v["aligned_recovered"] and not v["base_recovered"]])
    add("duration",sorted(marked,key=lambda v:(-abs(v["prepared_duration"]-clean[v["id"]]["prepared_duration"]),v["row"])))
    add("vctk",[v for v in marked if v["corpus"]=="vctk"])
    add("unchanged",[v for v in marked if v["ref_text"]==v["original_ref"]])
    add("longest",sorted(marked,key=lambda v:(-v["aligned_duration"],v["row"])))
    return examples

def stats(records,base):
    groups=[]
    bands=[]
    for name in ("all",*CORPORA):
        for kind in KINDS:
            part=[v for v in records if v["kind"]==kind and (name=="all" or v["corpus"]==name)]
            if not part:continue
            groups.append(counts(name,kind,part))
            if name=="all":bands.extend(intervals(part,kind))
    ids=[v["id"] for v in records if v["kind"]=="marked"]
    assert len(ids)==len(set(ids)) and len(records)==len(ids)*2
    clean={v["id"]:v for v in records if v["kind"]=="clean"}
    different=sum(v["prepared_duration"]!=clean[v["id"]]["prepared_duration"] for v in records if v["kind"]=="marked")
    return dict(pairs=len(ids),observations=len(records),different_lengths=different,groups=groups,overview=primary_groups(base),
                bands=bands,examples=select_examples(records),ids=ids)

def compile_reference(build):
    present=[build.need(build.root/"reference"/name/"complete.json") for name in STAGES]
    if not all(present):return
    from lab.summarize import to_csv
    records,evidence=build_records(build.root,build.rows,build.full)
    meta=stats(records,build.rows)
    meta["evidence"]=evidence
    build.meta["reference"]=meta
    for name,data in ((TABLES[1],records),(COUNTS,meta["groups"]),(OVERVIEW,meta["overview"]),(INTERVALS,meta["bands"])):
        to_csv(build.out/name,data)
    with (build.out/DETAIL).open("x",encoding="utf8",newline="\n") as f:
        for row in records:print(json.dumps(row,ensure_ascii=False,separators=(",",":"),allow_nan=False),file=f)
