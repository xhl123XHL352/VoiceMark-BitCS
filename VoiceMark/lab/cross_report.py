"""Compare paired executions without adding any observations to the primary experiments."""
from pathlib import Path
from collections import Counter
import json,csv,sys,math
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"core")]
from vmkit.common import read_jsonl,dump
from tools.restore import checksum as digest
from studio.decision import votes
from lab.trial import SETS,read
from lab.statistics_vm import compare

def load(loc,n):
    table=loc/"results.jsonl"
    log=read(loc/"complete.json")
    assert digest(table)==log["table_sha256"]
    assert digest(loc/"protocol.json")==log["protocol_sha256"]
    proto=read(loc/"protocol.json")
    rows=read_jsonl(table)
    assert len(rows)==n
    return log,proto,rows

def validate_files(proof):
    for name,h in proof["files"].items():
        assert digest(ROOT/name)==h,name

def layers(root,full=False):
    states=[]
    for loc in ("mechanism","crossdevice"):
        path=root/loc
        log,proto,rows=load(path,44)
        assert digest(ROOT/"lab/mechanism.py")==proto["script"]
        assert digest(ROOT/"studio/signal.py")==proto["wave"]
        assert digest(ROOT/"studio/replica.py")==proto["replica"]
        assert log["same_pcm"]==sum(r["identical_wav"] for r in rows)
        assert log["same_pred"]==sum(r["reference_pred"]==r["replica_pred_same_input"] for r in rows)
        assert log["max_float_delta"]==max(r["float_delta"] for r in rows)
        assert log["max_frame_delta"]==max(r["max_frame_delta"] for r in rows)
        for r in rows:
            assert len(r["conditions"])==9 and r["conditions"][-1]["policy"]=="all"
            assert r["identical_wav"]==(r["reference_wav"]==r["conditions"][-1]["sha256"])
            if full:
                assert r==read(path/"rows"/(r["id"]+".json"))
                for c in r["conditions"]:assert digest(path/c["file"])==c["sha256"]
        states.append((log,proto,rows))
    (a,pa,ra),(b,pb,rb)=states
    assert pa["ids"]==pb["ids"] and pa["design"]==pb["design"] and pa["weights"]==pb["weights"]
    pairs=[]
    for u,v in zip(ra,rb):
        assert all(u[k]==v[k] for k in ("id","truth","input","lookup"))
        for x,y in zip(u["conditions"],v["conditions"]):
            assert x["policy"]==y["policy"] and x["truth"]==y["truth"]
            pairs.append(dict(id=u["id"],policy=x["policy"],truth=x["truth"],
               first=x["pred"],second=y["pred"],first_sha256=x["sha256"],second_sha256=y["sha256"],
               same_file=x["sha256"]==y["sha256"],same_payload=x["pred"]==y["pred"],
               same_gate=(x["score"]>=.01)==(y["score"]>=.01),score_delta=abs(x["score"]-y["score"])))
    info=dict(first=dict(device=pa["environment"],**a),second=dict(device=pb["environment"],**b),n=len(pairs),
              same_file=sum(r["same_file"] for r in pairs),same_gate=sum(r["same_gate"] for r in pairs),
              same_payload=sum(r["same_payload"] for r in pairs),max_score_delta=max(r["score_delta"] for r in pairs))
    return info,pairs

def repeated_open(root,full=False):
    data=[]
    for loc in ("trials","cpu"):
        path=root/loc/"open"
        log,proto,rows=load(path,640)
        validate_files(proto)
        for f,h in proto["core"].items():assert digest(ROOT/"core/vmkit"/f)==h
        if full:
            for r in rows:
                assert r==read(path/"rows"/(r["id"]+".json"))
                for tr in r["traces"]:assert digest(path/tr["file"])==tr["file_sha256"]
        data.append((proto,rows))
    (pa,ra),(pb,rb)=data
    assert {k:v for k,v in pa.items() if k!="environment"}=={k:v for k,v in pb.items() if k!="environment"}
    items=[];sources=[];paired=[]
    for u,v in zip(ra,rb):
        assert all(u[k]==v[k] for k in ("id","speaker","input_sha256","audio","index"))
        assert len(u["traces"])==len(v["traces"])==3
        for x,y in zip(u["traces"],v["traces"]):
            assert x["kind"]==y["kind"] and x["truth"]==y["truth"]
            a=votes(x["score"],x["pred"])
            b=votes(y["score"],y["pred"])
            items.append(dict(id=u["id"],kind=x["kind"],truth=x["truth"],first=x["pred"],second=y["pred"],
               first_sha256=x["file_sha256"],second_sha256=y["file_sha256"],first_score=x["score"],second_score=y["score"],
               same_file=x["file_sha256"]==y["file_sha256"],same_payload=x["pred"]==y["pred"],
               same_gate=(x["score"]>=.01)==(y["score"]>=.01),same_demo=a["demo"]==b["demo"],
               same_bit2=a["bit2"]==b["bit2"],score_delta=abs(x["score"]-y["score"])))
            for bucket,r in ((sources,x),(paired,y)):
                bucket.append(dict(id=u["id"],speaker=u["speaker"],kind=r["kind"],pred=r["pred"],score=r["score"],truth=r["truth"]))
    states=[compare(z)["counts"] for z in (sources,paired)]
    info=dict(first=dict(device=pa["environment"],counts=states[0]),second=dict(device=pb["environment"],counts=states[1]),
              n=len(items),sources=len(ra),max_score_delta=max(r["score_delta"] for r in items),
              **{k:sum(r[k] for r in items) for k in ("same_file","same_payload","same_gate","same_demo","same_bit2")})
    return info,items

def independent(root,name,full=False):
    path=root/"independent"/name
    main=root/"trials"/name
    count=read(main/"complete.json")["count"]
    log,proto,rows=load(path,count)
    orig,op,refs=load(main,count)
    validate_files(proto)
    assert proto["trace_order"]==op["trace_order"]
    assert proto["reference_table"]==orig["table_sha256"] and proto["reference_protocol"]==orig["protocol_sha256"]
    reads=writes=0
    counts=Counter()
    max_score=max_wave=0
    mismatch=[]
    for r,t in zip(rows,refs):
        assert r["id"]==t["id"] and t["input_sha256"]==r["input_sha256"] and r["index"]==t["index"]
        assert len(t["traces"])==len(r["checks"])==len(proto["trace_order"])
        assert r["same_clean"]==(r["clean_sha256"]==t["traces"][0]["file_sha256"])
        counts["same_clean"]+=r["same_clean"]
        for x,y in zip(r["checks"],t["traces"]):
            assert x["file_sha256"]==y["file_sha256"] and x["kind"]==y["kind"]
            assert x["bit_difference"]==sum(a!=b for a,b in zip(x["pred"],y["pred"]))
            assert x["score_delta"]==abs(x["score"]-y["score"])
            assert x["same_gate"]==((x["score"]>=.01)==(y["score"]>=.01))
            assert len(x["pred"])==len(y["pred"])==16 and x["frames"]>0 and 0<=x["score"]<=1
            max_score=max(x["score_delta"],max_score)
            reads+=1
            counts["same_payload"]+=x["pred"]==y["pred"]
            counts["bit_differences"]+=x["bit_difference"]
            counts["same_gate"]+=x["same_gate"]
            if "same_wav" in x:
                assert x["same_wav"]==(x["generated_sha256"]==y["file_sha256"])
                assert 0<=x["pcm_max_abs_error"]<=2
                max_wave=max(max_wave,x["pcm_max_abs_error"])
                writes+=1;counts["same_wav"]+=x["same_wav"]
            if "same_demo" in x:
                a=votes(x["score"],x["pred"]);b=votes(y["score"],y["pred"])
                for k in ["demo","bit2"]:
                    assert x["same_"+k]==(a[k]==b[k])
                    counts["same_"+k]+=a[k]==b[k]
            if not (x["same_gate"] and x["pred"]==y["pred"] and x.get("same_wav",True)):
                mismatch.append(dict(corpus=name,id=r["id"],kind=x["kind"],score=y["score"],repeat_score=x["score"],
                     pred=y["pred"],repeat_pred=x["pred"],sha256=y["file_sha256"],generated=x.get("generated_sha256")))
    assert log["inputs"]==count and log["reads"]==reads and log["writes"]==writes
    assert log["max_wave_delta"]==max_wave and log["max_score_delta"]==max_score
    for k,num in counts.items():assert log[k]==num
    return dict(**log,device=proto["device"]),mismatch

def reread(root,folder):
    from lab.redecode import recordings
    path=root/folder
    log=read(path/"complete.json")
    source=read(path/"protocol.json")["source"]
    old,table,expected=recordings(root,source)
    log,proto,rows=load(path,len(expected))
    assert proto["synth"]==old and proto["table"]==table and proto["decode"]["device"]!=old["device"]
    assert proto["script"]==digest(ROOT/"lab/redecode.py") and proto["reader"]==digest(ROOT/"studio/replica.py")
    for x,y in zip(rows,expected):
        assert all(x[k]==v for k,v in y.items())
        assert x["same_pred"]==(x["pred"]==y["source_pred"]) and x["same_gate"]==((x["score"]>=.01)==(x["source_score"]>=.01))
        assert x["score_delta"]==abs(x["score"]-y["source_score"])
    assert log["same_pred"]==sum(r["same_pred"] for r in rows) and log["same_gate"]==sum(r["same_gate"] for r in rows)
    assert log["max_score_delta"]==max(r["score_delta"] for r in rows)
    return dict(source=source,encoder=old["device"],reader=proto["decode"]["device"],**log),rows

def compile_report(records,out,full=False):
    """Additional paired runs are optional for fresh reproductions."""
    from lab.summarize import to_csv
    meta={}
    if all((records/f/"complete.json").is_file() for f in ("mechanism","crossdevice")):
        data,rows=layers(records,full)
        meta["layers"]=data
        to_csv(out/"devices-layers.csv",rows)
    if (records/"cpu/open/complete.json").is_file():
        data,rows=repeated_open(records,full)
        meta["open"]=data
        to_csv(out/"devices-open.csv",rows)
    pair_list=[]
    for logdir in ("read_gpu","read_cpu","open_read_gpu","open_read_cpu"):
        if (records/logdir/"complete.json").is_file():
            result,rr=reread(records,logdir)
            meta.setdefault("fixed_wav",{})[logdir]=result
            pair_list.extend(dict(group=logdir,**r) for r in rr)
    if pair_list:to_csv(out/"fixed-source.csv",pair_list)
    extra={};mismatches=[]
    for name in SETS:
        if (records/"independent"/name/"complete.json").is_file():
            extra[name],diff=independent(records,name,full)
            mismatches.extend(diff)
    if extra:
        meta["independent"]=extra
        to_csv(out/"implementation.csv",[dict(corpus=k,**{x:y for x,y in v.items() if x!="device"}) for k,v in extra.items()])
        if mismatches:to_csv(out/"implementation-differences.csv",mismatches)
    return meta
