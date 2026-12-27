"""Match paired MaskGCT cases by ID and hash. This diagnostic never increases the primary n."""
from pathlib import Path
from collections import Counter,defaultdict
import sys,math
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"core")]
from lab.trial import read,sha
from lab.thread_controls import Replay,COMBOS,STAGES,MASK
from vmkit.common import read_jsonl,stable_seed,code_fingerprint
from studio.decision import validate_bits

def thread_schedule(top,suite):
    def local(arg):
        return str(arg).replace(str(top),"{OUT}").replace(str(ROOT),"{PROJECT}").replace("\\","/")
    jobs=[]
    class Plan(Replay):
        def __init__(self):
            self.root=top
            self.suite=suite
        def one(self,*tags):
            jobs.append(tuple(map(local,tags)))
    obj=Plan()
    for phase in STAGES:obj.apply(phase)
    return Counter(jobs)

def prompt_table(home,full):
    done=read(home/"completion.json")
    assert sha(home/"protocol.json")==done["protocol_sha256"]
    assert sha(home/"results.jsonl")==done["results_sha256"]
    proto=read(home/"protocol.json")
    items=read_jsonl(home/"results.jsonl")
    assert len(items)==done["rows"] and len(proto["manifest"])==done["samples"]
    if full:
        for item in items:
            assert sha(home/item["audio"])==item["audio_sha256"]
    return proto,{(r["id"],r["condition"]):r for r in items}

def probes(records,action,w,s,full=False):
    tag=f"w{w}_s{s}"
    base=action.prompts_folder(w)
    path=action.generation(w,s)
    ref=prompt_table(base,full)
    args,source=ref
    meta=read(path/"protocol.json")
    assert meta["source"]==read(base/"completion.json") and meta["code"]==sha(ROOT/"core/mask_staged.py")
    assert meta["device"]=="cpu"
    import hashlib,json
    core_settings={k:v for k,v in meta.items() if k!="source"}
    settings_sha=hashlib.sha256(json.dumps(core_settings,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    checks={k:read(path/(k+".json")) for k in MASK[:-1]}
    assert all(len(v)==16 for v in checks.values())
    for table,lock in (("clones","synthesize"),("results","decode")):
        assert read(path/(lock+".json"))["sha256"]==sha(path/(table+".jsonl"))
    audio=read_jsonl(path/"clones.jsonl")
    primary=read_jsonl(path/"results.jsonl")
    repeat=action.root/"read5"/tag
    proto=read(repeat/"protocol.json")
    final=read(repeat/"complete.json")
    assert proto["fixed"]==sha(path/"clones.jsonl") and proto["first_read"]==sha(path/"results.jsonl")
    assert proto["script"]==sha(ROOT/"lab/thread_read.py") and proto["code"]==code_fingerprint()
    assert proto["environment"]["threads"]==5
    assert final["protocol_sha256"]==sha(repeat/"protocol.json") and final["table_sha256"]==sha(repeat/"results.jsonl")
    alt=read_jsonl(repeat/"results.jsonl")
    assert len(audio)==len(primary)==len(alt)==final["count"]==16
    rows=[]
    for i,(u,x,y) in enumerate(zip(audio,primary,alt)):
        assert all(u[k]==x[k] for k in u)
        uid=u["id"];ident=u["key"]
        assert ident==y["key"] and u["positive"]==(i%2==1)
        assert uid==args["manifest"][i//2]["id"] and u["tts_seed"]==stable_seed(2025,uid+":tts")
        ref=source[uid,"wm_identity" if u["positive"] else "original"]
        assert ref["audio_sha256"]==u["prompt_sha256"] and ref["audio"]==u["prompt"]
        assert u["audio_sha256"]==y["sha256"]==checks["wave"][ident]
        assert all(0<=q<=1 for q in (y["score"],x["score"]))
        a=validate_bits(x["prediction"]);b=validate_bits(y["pred"])
        truth=u["watermark"] if u["positive"] else None
        if truth:assert x["bit_errors"]==sum(i!=j for i,j in zip(a,truth))
        if full:
            assert sha(path/u["audio"])==u["audio_sha256"]
            assert y==read(repeat/"rows"/(ident+".json"))
            for step in MASK[:-2]:assert sha(path/"cache"/(ident+"_"+step+".pt"))==checks[step][ident]
        row=dict(experiment=tag,writer=w,synthesis=s,id=uid,kind="marked" if u["positive"] else "clean",
                 seed=u["tts_seed"],reference=u["ref_text"],target=u["target_text"],truth=truth,
                 file=(path/u["audio"]).relative_to(records).as_posix(),sha256=y["sha256"],
                 prompt_file=(base/u["prompt"]).relative_to(records).as_posix(),prompt=u["prompt_sha256"],
                 prompt_pred=ref["prediction"],pred4=a,pred5=b,score4=x["score"],score5=y["score"],
                 same_read=a==b,same_gate=(x["score"]>=.01)==(y["score"]>=.01))
        row["settings_sha256"]=settings_sha
        for stage,h in checks.items():row[stage+"_sha256"]=h[ident]
        rows.append(row)
    return rows

def compile_threads(build):
    from lab.summarize import to_csv
    records=build.root
    top=records/"threads"
    if not build.need(top/"read5/w4_s6/complete.json"):return
    obj=object.__new__(Replay)
    obj.root=top;obj.suite=records/"suite"
    base=read(obj.prompts_folder(4)/"protocol.json")
    alt=read(obj.prompts_folder(5)/"protocol.json")
    assert base==alt
    demo=read(obj.prompts_folder("demo")/"protocol.json")
    assert demo["manifest"]==base["manifest"][:8] and demo["index"]==sha(ROOT/"samples/demo-inputs/index.json")
    assert demo["script"]==sha(ROOT/"lab/prompt_input.py") and demo["implementation"]==code_fingerprint()
    rows=[];statistics=[];reference=None
    for w,s in COMBOS:
        group=probes(records,obj,w,s,build.full)
        if reference is None:reference=group
        for x,y in zip(reference,group):
            assert all(x[k]==y[k] for k in ("id","kind","seed","reference","target","truth"))
            if y["kind"]=="clean":assert y["prompt"]==x["prompt"]
            y["same_wave_as_main"]=x["sha256"]==y["sha256"]
            y["same_prompt_as_main"]=x["prompt"]==y["prompt"]
        rows.extend(group)
        pos=[r for r in group if r["truth"] is not None]
        neg=[r for r in group if r["truth"] is None]
        assert len(pos)==len(neg)==8
        for threads in (4,5):
            field="pred"+str(threads)
            scores="score"+str(threads)
            correct=sum(sum(a==b for a,b in zip(r["truth"],r[field])) for r in pos)
            statistics.append(dict(experiment=group[0]["experiment"],writer=w,synthesis=s,reader=threads,n=8,
              correct=correct,bits=128,exact=sum(x["truth"]==x[field] for x in pos),
              positive_over=sum(r[scores]>=.01 for r in pos),negative_over=sum(r[scores]>=.01 for r in neg),
              same_prompt=sum(r["same_prompt_as_main"] for r in pos),
              same_wav=sum(r["same_wave_as_main"] for r in pos),same_clean_wav=sum(r["same_wave_as_main"] for r in neg)))
    assert len(rows)==80
    # Additional receipts for the same recording never enter the main signal table.
    primary={(r["id"],r["method"]):r for r in build.rows if r["bucket"]=="suite" and r["run"]=="mask8"}
    for row in reference:
        ref=primary[row["id"],"VoiceMark" if row["truth"] else "Original"]
        assert row["sha256"]==ref["sha256"] and row["pred4"]==ref["pred"] and row["score4"]==ref["score"]
    by_id=defaultdict(list)
    for row in rows:
        if row["truth"]:
            by_id[row["id"]].append({k:v for k,v in row.items() if not k.endswith("_sha256") and k not in ("target","reference")})
    build.meta["thread_checks"]=dict(settings=statistics,observations=len(rows)*2,same_read=sum(r["same_read"] for r in rows),
              same_gate=sum(r["same_gate"] for r in rows),files=len(rows),added_syntheses=len(rows)-len(reference),cases=by_id)
    to_csv(build.out/"mask-threads.csv",statistics)
    to_csv(build.out/"mask-matched.csv",rows)
