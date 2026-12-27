"""Read the untouched original archive as a historical reference AFTER finishing the new run.

No historical prediction, timing or score becomes a new observation. This is only a diff.
"""
from pathlib import Path
import argparse,sys,zipfile,hashlib,json,csv,io
from collections import Counter,defaultdict
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"core")]
from vmkit.common import digest,dump,read_jsonl
from lab.summarize import to_csv
from studio.decision import THRESHOLD,votes,NAMES
ORIGINAL="f8159c3c13e27d405abdcb74f1f6d92b82b305c5441d0c7f328bc0800a4204f8"

def original_device(z,new):
    """Document what is and isn't supported by the supplied ZIP. Do not execute any archived code."""
    import ast
    where="VoiceMark/code/transfer/sync_gpu.py"
    guard="VoiceMark/code/idle_guard.py"
    evidence="VoiceMark/results/gpu_check.json"
    second="VoiceMark/results/runs/gpu_check.json"
    info=json.loads(z.read(evidence))
    assert z.read(evidence)==z.read(second)
    script=ast.parse(z.read(where))
    fixed,=[v for v in ast.walk(script) if isinstance(v,ast.keyword) and v.arg=="gpu" and
            isinstance(v.value,ast.Constant) and v.value.value==info["gpu"]]
    measured,=[v for v in ast.walk(ast.parse(z.read(guard))) if isinstance(v,ast.Call)
               and isinstance(v.func,ast.Attribute) and v.func.attr=="get_device_name"]
    samples=info["pairs"]
    assert len(samples)==4 and all(v["cpu"]["id"]==v["gpu"]["id"] and
        v["cpu"]["input_sha256"]==v["gpu"]["input_sha256"] for v in samples)
    protocol=info["gpu_protocol"]
    assert protocol["device"]=="cuda"
    input_files={}
    for corpus,key in (("libri","gpu_protocol"),("vctk","cpu_protocol")):
        p=f"VoiceMark/results/scale/data/{corpus}.jsonl"
        code=hashlib.sha256(z.read(p)).hexdigest()
        assert code==info[key]["manifest"]["sha256"]==digest(ROOT/"lab"/(corpus+".jsonl"))
        input_files[corpus]=code
    names=[v.filename for v in z.infolist() if not v.is_dir()]
    paths={};worker=[];transferred=[]
    for f in names:
        data=z.read(f)
        if b"GPU worker" in data:worker.append(f)
        h=hashlib.sha256(data).hexdigest()
        if h==info["transfer_sha256"]:transferred.append(f)
        if f in (where,guard,evidence,second):paths[f]=h
    index=json.loads((new/"summary.json").read_text(encoding="utf8"))
    local=index["devices"]["libri"]
    return dict(old_label=info["gpu"],sync=where,literal_line=fixed.lineno,guard=guard,
                device_call_line=measured.lineno,device_type=protocol["device"],torch=protocol["torch"],
                pair_ids=[t["gpu"]["id"] for t in samples],inputs=input_files,
                files=len(names),file_hashes=paths,worker_text_occurs_in=worker,
                transfer_sha256=info["transfer_sha256"],transfer_hash_matches=transferred,
                named_archives={key:sum(Path(f).name.casefold()==key.casefold() for f in names)
                    for key in ("export_final.zip","VoiceMark_Data4600.zip","VoiceMark_Evidence.zip")},
                new_libri_device=local.get("gpu") or local["cpu"],new_libri_torch=local["torch"],
                new_libri_protocol_sha256=index["experiments"]["libri"]["protocol_sha256"])

def original_rows(z,name):
    info=z.getinfo("VoiceMark/results/"+name+".csv")
    if not 0<info.file_size<8000000:raise ValueError(name)
    return list(csv.DictReader(io.StringIO(z.read(info).decode("utf-8-sig"))))

def audioseal_reference(z,suite):
    prefix="VoiceMark/results/runs/cosy_controls/"
    files=[]
    for stage,name in (("synthesize","clones"),("decode","results")):
        raw=z.read(prefix+name+".jsonl")
        lock=json.loads(z.read(prefix+stage+".json"))
        assert hashlib.sha256(raw).hexdigest()==lock["sha256"]
        rows=list(map(json.loads,raw.decode("utf-8-sig").splitlines()))
        assert len(rows)==lock["rows"]==24
        files.append({v["id"]:v for v in rows if v["method"]=="AudioSeal"})
    made,detected=files
    assert len(made)==len(detected)==8
    reference={}
    for number,r in enumerate(suite,2):
        if r["run"]!="cosy_controls" or r["method"]!="AudioSeal":continue
        uid=r["id"];old=detected[uid]
        assert all(old[k]==v for k,v in made[uid].items())
        assert old["prediction"]==r["prediction"] and old["audio_sha256"]==r["sha256"]
        reference[uid]=(number,old)
    assert sorted(n for n,r in reference.values())==list(range(650,658))
    return reference

def audioseal_replays(reference,new,out,partial):
    source=new/"audioseal-cosy.csv"
    if partial and not source.exists():return None
    records=[]
    with source.open(encoding="utf-8-sig",newline="") as f:
        for row in csv.DictReader(f):
            uid=row["id"];number,old=reference[uid]
            assert old["ref_text"]==row["ref_text"] and old["target_text"]==row["target"]
            assert old["tts_seed"]==int(row["seed"]) and old["watermark"]==row["truth"]
            records.append(dict(archive_row=number,id=uid,observation=int(row["source_row"]),
                arm=row["arm"],threads=int(row["threads"]),seed=old["tts_seed"],
                prompt=row["prompt"],archive_prompt=old["prompt_sha256"],
                output=row["sha256"],archive_output=old["audio_sha256"],
                prediction=row["pred"],archive_prediction=old["prediction"],score=row["score"],archive_score=old["score"],
                same_prompt=row["prompt"]==old["prompt_sha256"],same_output=row["sha256"]==old["audio_sha256"],
                same_prediction=row["pred"]==old["prediction"]))
    records.sort(key=lambda r:(r["archive_row"],r["arm"],r["threads"]))
    assert len(records)==len({(r["id"],r["arm"],r["threads"]) for r in records})==34
    to_csv(out/"audioseal-replay.csv",records)
    unresolved=[n for n in range(650,658) if not any(r["same_prediction"] and r["archive_row"]==n for r in records)]
    return dict(rows=len(records),same_prompts=sum(v["same_prompt"] for v in records),
                same_waves=sum(v["same_output"] for v in records),same_candidates=sum(v["same_prediction"] for v in records),
                unmatched=unresolved)

def mask_reference(z,suite):
    base="VoiceMark/results/runs/mask8/"
    raw=z.read(base+"results.jsonl")
    assert hashlib.sha256(raw).hexdigest()==json.loads(z.read(base+"decode.json"))["sha256"]
    cfg=json.loads(z.read(base+"protocol.json"))
    core={k:v for k,v in cfg.items() if k!="source"}
    settings=hashlib.sha256(json.dumps(core,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    old={(v["id"],v["method"]):v for v in map(json.loads,raw.decode("utf-8-sig").splitlines())}
    assert len(old)==16
    for item in suite:
        if item["run"]!="mask8":continue
        v=old[item["id"],item["method"]]
        assert item["sha256"]==v["audio_sha256"] and item["prediction"]==v["prediction"]
    return settings,old

def replay_entry(r,settings,old):
    pos=r["kind"]=="marked"
    v=old[r["id"],"VoiceMark" if pos else "Original"]
    return dict(experiment=r["experiment"],writer=r["writer"],synthesis=r["synthesis"],id=r["id"],kind=r["kind"],
                file=r["file"],archive_prompt=v["prompt_sha256"],current_prompt=r["prompt"],
                archive_wave=v["audio_sha256"],current_wave=r["sha256"],
                archive_prediction=v["prediction"],reader4=r["pred4"],reader5=r["pred5"],
                same_prompt=v["prompt_sha256"]==r["prompt"],same_wave=v["audio_sha256"]==r["sha256"],
                same_ref=v["ref_text"]==r["reference"],same_text=v["target_text"]==r["target"],
                same_seed=v["tts_seed"]==int(r["seed"]),same_settings=settings==r["settings_sha256"],
                same_pred4=v["prediction"]==r["pred4"],same_pred5=v["prediction"]==r["pred5"])

def mask_replays(reference,new,out,partial):
    table=new/"mask-matched.csv"
    if partial and not table.exists():return None
    with table.open(encoding="utf-8-sig",newline="") as f:
        items=[replay_entry(v,*reference) for v in csv.DictReader(f)]
    groups=defaultdict(list)
    for r in items:groups[r["experiment"]].append(r)
    assert len(groups)==5 and len(items)==80 and all(len(v)==16 for v in groups.values())
    summary=[]
    for key,values in groups.items():
        pos=[v for v in values if v["kind"]=="marked"]
        assert len(pos)==8
        counts={k:sum(x[k] for x in values) for k in values[0] if k.startswith("same_")}
        summary.append(dict(experiment=key,writer=values[0]["writer"],synthesis=values[0]["synthesis"],
                            marked_prompts=sum(x["same_prompt"] for x in pos),n=len(values),**counts))
    to_csv(out/"mask-replay.csv",items)
    return dict(settings_without_source_sha256=reference[0],rows=len(items),groups=summary)

def compare(old,new,out,*,partial=False):
    if not __debug__:raise RuntimeError("Do not use -O.")
    assert digest(old)==ORIGINAL,"Use the originally supplied project ZIP."
    with zipfile.ZipFile(old) as z:
        device=original_device(z,new)
        scale=original_rows(z,"scale_snapshot")
        suite=original_rows(z,"predictions")
        reference=mask_reference(z,suite)
        baseline=audioseal_reference(z,suite)
    assert len(scale)==4600 and len(suite)==744
    rows=read_jsonl(new/"signals.jsonl")
    by={(r["corpus"],r["id"],r["kind"]):r for r in rows if r["bucket"]=="direct"}
    cases={r["file"].removeprefix("suite/"):r for r in rows if r["bucket"]=="suite"}
    assert len(cases)==sum(r["bucket"]=="suite" for r in rows)
    comparisons=[];seen=set()
    def add(group,r,order,pred,status,audio,source=None,score=None,seconds=None):
        assert r["row"] not in seen
        seen.add(r["row"])
        same=None if status=="signal_only" else r["pred"]==(pred or None) and status==r["status"]
        archived_score=float(score) if score else None
        archived_seconds=float(seconds) if seconds else None
        comparable=archived_score is not None and r["score"] is not None
        same_audio=r["sha256"]==audio if audio else None
        old_delta=[i for i,(a,b) in enumerate(zip(r["truth"],pred),1) if a!=b] if r["truth"] and pred else None
        current_delta=[i for i,(a,b) in enumerate(zip(r["truth"],r["pred"]),1) if a!=b] if r["truth"] and r["pred"] else None
        changed_bits=[i for i,(a,b) in enumerate(zip(pred,r["pred"]),1) if a!=b] if pred and r["pred"] else []
        extra={}
        if comparable and r["method"] in ("VoiceMark","SpeechTokenizer","Original") and pred and r["pred"]:
            prev=votes(archived_score,pred)
            fresh=votes(r["score"],r["pred"])
            extra=dict(replayed_archive_gate=archived_score>=THRESHOLD,replayed_new_gate=r["score"]>=THRESHOLD,
                       replayed_archive_name=NAMES.get(prev["bit2"]),replayed_new_name=NAMES.get(fresh["bit2"]),
                       replayed_same_gate=(archived_score>=THRESHOLD)==(r["score"]>=THRESHOLD),
                       replayed_same_label=prev["bit2"]==fresh["bit2"])
        comparisons.append(dict(section=group,source_row=order,run=r["run"],id=r["id"],kind=r["kind"],method=r["method"],
               observation=r["row"],same_input_sha256=source,same_audio_digest_field=same_audio,
               same_prediction_or_status=same,truth=r["truth"],archive_declared_status=status,
               archive_declared_pred=pred or None,archive_declared_score=archived_score,
               archive_declared_wav_sha256=audio or None,archive_declared_item_seconds=archived_seconds,
               archive_error_positions_1based=" ".join(map(str,old_delta)) if old_delta is not None else None,
               new_status=r["status"],new_pred=r["pred"],new_sha256=r["sha256"],new_score=r["score"],
               new_error_positions_1based=" ".join(map(str,current_delta)) if current_delta is not None else None,
               new_item_seconds=r.get("item_seconds") if archived_seconds is not None else None,
               archive_to_new_bit_changes_1based=" ".join(map(str,changed_bits)) or None,
               absolute_score_difference=abs(archived_score-r["score"]) if comparable else None,**extra))
    for i,r in enumerate(scale,2):
        for k in ("clean","marked"):
            v=by[r["corpus"],r["id"],k]
            if k=="marked":assert r["watermark"]==v["truth"]
            add("direct_"+k,v,i,r["clean_prediction" if k=="clean" else "prediction"],"decoded",
                r["original_sha256" if k=="clean" else "wm_sha256"],r["input_sha256"]==v["source_sha256"],
                r["clean_score" if k=="clean" else "score"],r["seconds"])
    for i,r in enumerate(suite,2):
        ref=r["file"].removeprefix("runs/")
        if partial and ref not in cases:continue
        v=cases[ref]
        assert (r["run"],r["id"])==(v["run"],v["id"])
        if r["method"]:assert r["method"]==v["method"]
        if v["truth"]:assert v["truth"]==r["watermark"]
        status="decoded" if r["prediction"] else ("no_payload" if r["status"]=="no_payload" else "signal_only")
        add("suite",v,i,r["prediction"],status,r["sha256"],score=r["score"])
    if not partial:assert len(seen)==9200+744
    grouped=defaultdict(list)
    for v in comparisons:
        name=v["section"]
        grouped[name].append(v)
        if name=="suite":grouped["suite/"+v["run"]].append(v)
    stats={}
    for k,part in grouped.items():
        stats[k]=dict(rows=len(part),same_prediction=sum(a["same_prediction_or_status"] is True for a in part),
                      different_prediction=sum(a["same_prediction_or_status"] is False for a in part),
                      no_reading=sum(a["same_prediction_or_status"] is None for a in part),
                      declared_sha256_same=sum(a["same_audio_digest_field"] is True for a in part),
                      different_on_declared_same_audio=sum(a["same_audio_digest_field"] is True and a["same_prediction_or_status"] is False for a in part),
                      replayed_voice_reads=sum("replayed_same_gate" in a for a in part),
                      replayed_gate_changed=sum(a.get("replayed_same_gate") is False for a in part),
                      replayed_label_changed=sum(a.get("replayed_same_label") is False for a in part),
                      compared_scores=sum(a["absolute_score_difference"] is not None for a in part),
                      exact_scores=sum(a["absolute_score_difference"]==0 for a in part),
                      declared_sha256_unknown=sum(a["same_audio_digest_field"] is None for a in part),
                      same_input=sum(a["same_input_sha256"] is True for a in part) if k.startswith("direct") else None)
    # Only compare groups with a 16-bit ground truth in both tables. Do not count
    # guessing on clean speech as recovering a watermark, or use old accuracy fields.
    positive=[]
    for key in ("direct_marked","libri32","vctk12","f5_8","sentences/f5_8","cosy8","sentences/cosy8","mask8"):
        part=[q for q in grouped[key if key=="direct_marked" else "suite/"+key]
              if q["method"]=="VoiceMark" and q["truth"]]
        if not part:
            assert partial,key
            continue
        assert len(part)=={"direct_marked":4600,"libri32":32,"vctk12":12}.get(key,8)
        row=dict(group=key,n=len(part),bits=len(part)*16)
        for field,name in (("archive_declared_pred","archive"),("new_pred","rerun")):
            values=[(x["truth"],x[field]) for x in part]
            assert all(len(a)==len(b)==16 for a,b in values)
            row[name+"_correct"]=sum(sum(i==j for i,j in zip(a,b)) for a,b in values)
            row[name+"_exact"]=sum(a==b for a,b in values)
        row["changed_prediction"]=sum(q["archive_declared_pred"]!=q["new_pred"] for q in part)
        row["same_wave"]=sum(q["same_audio_digest_field"] is True for q in part)
        positive.append(row)
    out.mkdir(parents=True,exist_ok=False)
    to_csv(out/"positive-groups.csv",positive)
    to_csv(out/"checks.csv",comparisons)
    to_csv(out/"different-decoding.csv",[r for r in comparisons if r["same_prediction_or_status"] is False])
    spot=[r for r in comparisons if (r["section"]=="suite" and r["source_row"] in (4,651,653,655,656,745)) or
          (r["id"]=="2300-131720-0041" and r["method"] in ("VoiceMark","Original") and r["kind"] in ("clean","original") and
              r["run"] in ("libri","libri32")) or (r["section"]=="direct_marked" and r["id"]=="p268_327")]
    to_csv(out/"review-rows.csv",spot)
    audio=audioseal_replays(baseline,new,out,partial)
    repeats=mask_replays(reference,new,out,partial)
    dump(out/"comparison.json",dict(archive_device=device,audioseal_replay=audio,mask_replay=repeats,positive_groups=positive,scope="old table fields versus new measured data; not a validation of old model runs",
         original_zip_sha256=ORIGINAL,observations_sha256=digest(new/"signals.jsonl"),partial=partial,groups=stats))
    for k in ("direct_clean","direct_marked","suite"):print(k,stats.get(k))
if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("archive",type=Path)
    ap.add_argument("--data",type=Path,default=ROOT/"data")
    ap.add_argument("--out",type=Path,required=True)
    args=ap.parse_args()
    compare(args.archive,args.data,args.out)
