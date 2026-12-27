"""Join the two independent English transcripts by recording path AND waveform digest."""
from collections import defaultdict
import wave
from lab.content import distance,tokens
from lab.second_asr import ARMS,MODEL,DIGEST,PARAMS,sources,valid,jobs,sha,read,read_jsonl,PLAN

def catalog(rows):
    out={}
    for r in rows:
        if r.get("asr") is None or r["bucket"] not in ("suite","expanded") or r["corpus"]=="mandarin":continue
        assert r["file"] not in out
        out[r["file"]]=(r,"")
        if "upper_file" in r:
            assert r["upper_file"] not in out
            out[r["upper_file"]]=(r,"upper_")
    return out

def condition(rows):
    first=rows[0]
    example=min(rows,key=lambda v:(-v["main_edits"],v["row"]))
    total=lambda key:sum(r[key] for r in rows)
    return dict(arm=first["arm"],corpus=first["corpus"],kind=first["kind"],n=len(rows),
                units=total("units"),main_edits=total("main_edits"),second_edits=total("second_edits"),
                main_exact=sum(r["main_edits"]==0 for r in rows),second_exact=sum(r["second_edits"]==0 for r in rows),
                same=total("same"),main_above=sum(r["main_edits"]>r["units"] for r in rows),
                second_above=sum(r["second_edits"]>r["units"] for r in rows),
                example=example["row"],example_wave=example["sha256"])

def compile_second(build):
    from lab.summarize import to_csv
    inventory=catalog(build.rows)
    groups=defaultdict(list)
    details=[]
    arms={}
    for arm,n in ARMS.items():
        base=build.root/"second_asr"/arm
        if not build.need(base/"complete.json"):continue
        items,tables=jobs(build.root,arm)
        if build.partial and any(v["file"] not in inventory for v in items):
            build.issues.append("Awaiting main ASR / "+arm)
            continue
        done=read(base/"complete.json");proto=read(base/"protocol.json")
        assert done["count"]==n and done["protocol_sha256"]==sha(base/"protocol.json")
        assert done["table_sha256"]==sha(base/"results.jsonl")
        assert proto["arm"]==arm and proto["n"]==n and proto["settings"]==PARAMS and proto["tables"]==tables
        assert proto["code"]==sources() and proto["weights"]==DIGEST and proto["model"]==MODEL
        assert proto["whisper"]=="20240930" and proto["environment"]["device"] in ("cpu","cuda")
        measured=read_jsonl(base/"results.jsonl")
        assert len(measured)==len(items)==len(list((base/"rows").glob("*.json")))==n
        arms[arm]=dict(count=n,complete_sha256=sha(base/"complete.json"),table_sha256=done["table_sha256"],
                       protocol_sha256=done["protocol_sha256"],device=proto["environment"]["device"])
        for item,obs in zip(items,measured):
            valid(obs,item)
            r,pre=inventory.pop(item["file"])
            assert arm.startswith("upper-")==bool(pre)
            h=r["upper_wave" if pre else "sha256"]
            assert h==obs["sha256"]
            if build.full:
                p=build.root/item["file"]
                assert sha(p)==h and read(base/"rows"/f"{item['item']:05}.json")==obs
                with wave.open(str(p)) as f:
                    assert f.getframerate()==obs["sample_rate"] and f.getnframes()==obs["frames"]
            main=r[pre+"asr"];second=obs["transcript"];ref=r[pre+"target"]
            z=distance(ref,main,"en")
            u=distance(ref,second,"en")
            if pre:assert (z["units"],z["edits"])==(r["upper_units"],r["upper_edits"])
            elif arm=="suite":assert (z["units"],z["edits"])==(r["words"],r["edits"])
            else:assert (z["units"],z["edits"])==(r["asr_units"],r["asr_edits"])
            kind=("marked" if r["truth"] else "clean") if arm=="suite" else r["kind"]
            same=tokens(main,"en")==tokens(second,"en")
            length=obs["frames"]/obs["sample_rate"]
            value=dict(arm=arm,corpus=r["corpus"],kind=kind,row=r["row"],id=r["id"],item=item["item"],
                       sha256=h,duration=length,units=z["units"],main_edits=z["edits"],second_edits=u["edits"],
                       main_words=z["recognized"],second_words=u["recognized"],same=same,
                       target=ref,main=main,second=second)
            for k,v in dict(alt_asr=second,alt_edits=u["edits"],alt_words=u["recognized"],
                            alt_same=same,alt_duration=length,alt_item=item["item"]).items():
                r[pre+k]=v
            details.append(value)
            groups[arm,r["corpus"],kind].append(value)
    if not build.partial:assert not inventory and len(details)==sum(ARMS.values())
    if not details:return
    board=[condition(rows) for rows in groups.values()]
    def safe(t):
        return "'"+t if isinstance(t,str) and t.startswith(("=","+","-","@","\r","\t")) else t
    to_csv(build.out/"second-transcripts.csv",[{k:safe(t) for k,t in v.items()} for v in details])
    to_csv(build.out/"second-asr.csv",board)
    build.meta["second_asr"]=dict(arms=arms,groups=board,observations=len(details),settings=PARAMS,
                                  plan=sha(PLAN),model=MODEL,weights=DIGEST)
