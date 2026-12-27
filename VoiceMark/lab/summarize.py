"""Build the UI and CSV tables from completed observations. Never invent a missing prediction."""
from pathlib import Path
import sys,os,math,json,statistics,csv,hashlib,argparse
from collections import Counter,defaultdict
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"core")]
from lab.statistics_vm import summary,compare,domain,match_row,RULES,COLUMNS
from lab.trial import SETS,DIRECT,NEW,manifest
from vmkit.common import read_jsonl,dump,stable_seed
from tools.restore import checksum as digest
from studio.decision import LABELS,WORDS,validate_bits
def j(p):return json.loads(p.read_text(encoding="utf-8-sig"))

def to_csv(p,rows):
    if not rows:return
    fields=list(dict.fromkeys(k for r in rows for k in r))
    with p.open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.DictWriter(f,fields)
        w.writeheader()
        w.writerows(rows)

def by_field(rows,field):
    result=defaultdict(list)
    for r in rows:result[r[field]].append(r)
    return result
def avg(rows,key):
    nums=[r[key] for r in rows if r.get(key) is not None]
    return statistics.mean(nums) if nums else None

def bank_value(row,bank):
    truth=row["truth"]
    pred=row["pred"]
    assert len(bank)==len(set(bank))==100 and truth==bank[0]
    ds=[(int(pred,2)^int(m,2)).bit_count() for m in bank]
    v=min(ds)
    return 1-1/ds.count(v) if ds[0]==v else 1.

def checked(folder,table,meta,field,n):
    marker=j(folder/meta)
    p=folder/table
    assert digest(p)==marker[field],str(p)
    rows=read_jsonl(p)
    assert len(rows)==n,(str(p),n,len(rows))
    return rows

class Build:
    def __init__(self,records,out,partial=False,full=False):
        self.root=records.resolve()
        self.out=out.resolve()
        self.partial=partial
        self.full=full
        self.rows=[]
        self.cases=[]
        self.meta={"version":"2.0","complete":not partial,"experiments":{}}
        self.sources={}
        self.qa=[]
        self.issues=[]
        self.device_info={}
        self.ids=set()
        self.alignment=[]
        self.files=0

    def need(self,x):
        if x.is_file():return True
        if self.partial:
            self.issues.append(x.relative_to(self.root).as_posix())
            return False
        raise FileNotFoundError(x)

    def add(self,bucket,sub,p,item,*,group=None,kind=None,family="",method="VoiceMark",engine="",chain="raw",
            truth=None,score=None,pred=None,sp=None,src="",far=None,**extra):
        uid=item["id"]
        row=len(self.rows)+1
        key=(bucket,sub,uid,kind,method,chain)
        assert key not in self.ids,key
        self.ids.add(key)
        if pred is not None:assert len(pred) in (10,16) and not (set(pred)-{"0","1"})
        if truth is not None:
            assert len(truth) in (10,16) and not (set(truth)-{"0","1"})
            if pred is not None:assert len(pred)==len(truth)
        if score is not None:assert math.isfinite(score) and 0<=score<=1
        errors=sum(a!=b for a,b in zip(truth,pred)) if truth is not None and pred is not None else None
        status="decoded" if pred is not None else "no_payload" if truth is not None else "signal_only"
        if status=="no_payload":assert method=="WavMark"
        if status=="signal_only":assert method=="Original"
        if "errors" in item:assert item["errors"]==errors
        if "bit_errors" in item:assert item["bit_errors"]==errors
        if far is not None:assert 0<=far<=1 and errors is not None
        if item.get("bit_acc") is not None:assert abs(item["bit_acc"]-(1-errors/len(truth)))<1e-9
        if "message_exact" in item:assert item["message_exact"]==int(errors==0)
        rel=(p if isinstance(p,Path) else Path(p))
        assert not rel.is_absolute() and ".." not in rel.parts and rel.suffix==".wav"
        if self.full:
            assert digest(self.root/rel)==src,rel
            self.files+=1
        r=dict(row=row,bucket=bucket,corpus=group or sub,run=sub,id=uid,speaker=sp or item.get("speaker"),
               kind=kind,chain=chain,method=method,family=family,engine=engine,truth=truth,pred=pred,errors=errors,
               score=score,status=status,far=far,file=rel.as_posix(),sha256=src,**extra)
        self.rows.append(r)
        return r

    def trial(self,name):
        loc=self.root/"trials"/name
        if not self.need(loc/"complete.json"):return
        protocol=j(loc/"protocol.json");meta=j(loc/"complete.json")
        assert digest(loc/"protocol.json")==meta["protocol_sha256"]
        for f,h in protocol["files"].items():assert digest(ROOT/f)==h,f
        for f,h in protocol["core"].items():assert digest(ROOT/"core/vmkit"/f)==h,f
        sources=manifest(name)
        assert len(sources)==meta["count"]==protocol["rows"]
        rows=checked(loc,"results.jsonl","complete.json","table_sha256",len(sources))
        assert len({r["id"] for r in rows})==len(sources)
        dtype="direct" if name in DIRECT else "open"
        self.device_info[name]=protocol["environment"]
        for i,(r,s) in enumerate(zip(rows,sources)):
            uid=r["id"]
            assert uid==s["id"] and i==r["index"] and s["input_sha256"]==r["input_sha256"] and s["speaker"]==r["speaker"]
            assert r["seconds"]>0 and math.isfinite(r["seconds"])
            assert [x["kind"] for x in r["traces"]]==protocol["trace_order"]
            assert r["audio"]==s["audio"]
            assert uid not in self.sources
            self.sources[uid]=s["input_sha256"]
            if self.full:
                assert r==j(loc/"rows"/(uid+".json"))
                assert digest(ROOT/"dataset"/s["audio"])==s["input_sha256"]
            for x in r["traces"]:
                key=x["kind"].removeprefix("opus_")
                truth=None if key=="clean" else (s["watermark"] if dtype=="direct" else s[key])
                assert truth==x["truth"]
                if self.full and "opus" in x:assert digest(loc/x["opus"])==x["opus_sha256"]
                bank=x.get("bank",{})
                v=self.add(dtype,name,Path("trials")/name/x["file"],r,kind=key,chain="opus" if "opus" in x else "raw",
                           truth=truth,score=x["score"],pred=x["pred"],src=x["file_sha256"],far=bank.get("far_expected"),
                           duration=x["samples"]/16000,source_sha256=r["input_sha256"],si_snr_db=x.get("si_snr_db"),
                           item_seconds=r["seconds"],time=r["started"])
                if key!="clean":assert x["errors"]==v["errors"]
                if bank:
                    assert v["errors"]==bank["bit_errors"] and int(v["errors"]==0)==bank["message_exact"]
                if dtype=="open":match_row(v)
        self.meta["experiments"][name]=meta

    def reports(self):
        direct=[r for r in self.rows if r["bucket"]=="direct"]
        self.meta["direct"]={}
        for name,sub in [("all",direct),*by_field(direct,"corpus").items()]:
            if not sub:continue
            pool=by_field(sub,"kind")
            pos=pool["marked"]
            clean=pool["clean"]
            assert len(pos)==len(clean)
            ss=summary(pos)
            ss.update(speakers=len({r["speaker"] for r in pos}),clean_over=sum(r["score"]>=.01 for r in clean),
                      mean_si=avg(pos,"si_snr_db"),input_hours=sum(r["duration"] for r in clean)/3600,
                      unique_ids=len({r["truth"] for r in pos}),exact_missed=sum(not r["errors"] and r["score"]<.01 for r in pos))
            self.meta["direct"][name]=ss
        self.meta["open"]={}
        cols=[]
        pool=by_field([r for r in self.rows if r["bucket"]=="open" or r["family"]=="f5trio"],"corpus")
        if "dev-clean" in pool and "dev-other" in pool:
            pool["dev"]=pool["dev-clean"]+pool["dev-other"]
        for name,items in pool.items():
            info={}
            for chain,items1 in by_field(items,"chain").items():
                if name=="dev" and len({v["corpus"] for v in items1})<2:continue
                score=compare(items1)
                info[chain]=score
                for method in RULES:
                    cols.append(dict(corpus=name,chain=chain,n=score["n"],people=score["speakers"],rule=method,
                                     **score["counts"][method]))
            self.meta["open"][name]=info
        self.meta["domain"]=domain()
        self.meta["devices"]=self.device_info
        self.meta["labels"]=LABELS
        self.meta["design"]=j(ROOT/"lab/design.json")
        to_csv(self.out/"attribution.csv",cols)
        to_csv(self.out/"direct.csv",[dict(corpus=k,**v) for k,v in self.meta["direct"].items()])
        to_csv(self.out/"intervals.csv",[dict(corpus=c,chain=w,metric=k,**ci)
                for c,groups in self.meta["open"].items() for w,block in groups.items() for k,ci in block["ci"].items() if ci])
        main_speakers={r["speaker"] for r in direct}
        seen=set(main_speakers)
        for k in ("open","dev-clean","dev-other"):
            who={r["speaker"] for r in pool[k]}
            assert who.isdisjoint(seen) and None not in who
            seen.update(who)
        assert len(self.sources)==len(set(self.sources.values()))
        self.meta["trial_unique"]=len(self.sources)

    def mechanism(self):
        loc=self.root/"mechanism"
        if not self.need(loc/"complete.json"):return
        log=j(loc/"complete.json")
        proto=j(loc/"protocol.json")
        assert digest(loc/"protocol.json")==log["protocol_sha256"] and digest(ROOT/"studio/replica.py")==proto["replica"]
        values=checked(loc,"results.jsonl","complete.json","table_sha256",44)
        for v in values:
            if self.full:assert v==j(loc/"rows"/(v["id"]+".json"))
            assert [c["policy"] for c in v["conditions"]]==list(proto["design"])
            assert [int(v["truth"][j:j+4][::-1],2) for j in range(0,16,4)]==v["lookup"]
            for c in v["conditions"]:
                assert c["truth"]==(v["truth"] if proto["design"][c["policy"]] else None)
                if c["policy"]=="all":assert (c["sha256"]==v["reference_wav"])==v["identical_wav"]
                self.add("mechanism","levels",Path("mechanism")/c["file"],dict(c,id=v["id"],speaker=v["speaker"]),
                         kind=c["policy"],truth=c["truth"],score=c["score"],pred=c["pred"],src=c["sha256"],
                         si_snr_db=c["si_snr_db"],group="libri32" if v["source"].startswith("Libri") else "vctk12")
        assert log["same_pcm"]==sum(v["identical_wav"] for v in values)
        assert log["same_pred"]==sum(v["reference_pred"]==v["replica_pred_same_input"] for v in values)
        assert log["max_frame_delta"]==max(r["max_frame_delta"] for r in values)
        assert log["max_float_delta"]==max(r["float_delta"] for r in values)
        by=by_field([r for r in self.rows if r["bucket"]=="mechanism"],"kind")
        self.meta["mechanism"]=dict(log=log,conditions={key:dict(**summary(rows),mean_si=avg(rows,"si_snr_db"),
                                    active=proto["design"][key]) for key,rows in by.items()})
        self.meta["experiments"]["levels"]=log
        to_csv(self.out/"levels.csv",[dict(condition=k,**d) for k,d in self.meta["mechanism"]["conditions"].items()])

    def suite(self):
        base=self.root/"suite"
        info={}
        main={}
        banks={}
        paired={}
        bsrc=[]
        clone=[]
        qsrc={}
        for name,n in [("libri32",32),("vctk12",12)]:
            folder=base/name
            if not self.need(folder/"completion.json"):continue
            config=j(folder/"protocol.json")
            assert digest(folder/"protocol.json")==j(folder/"completion.json")["protocol_sha256"]
            values=checked(folder,"results.jsonl","completion.json","results_sha256",n*3)
            info.update({r["id"]:r for r in config["manifest"]})
            for v in values:
                uid=v["id"]
                m=info[uid]
                assert m["speaker"]==v["speaker"] and v["watermark"]==m["watermark"]
                k=v["condition"]
                method={"wm_identity":"VoiceMark","codec_reconstruction":"SpeechTokenizer","original":"Original"}[k]
                r=self.add("suite",name,Path("suite")/name/v["audio"],v,kind=k,family="source",method=method,
                           truth=v["watermark"] if v["positive"] else None,score=v["presence_score"],
                           pred=v["prediction"],src=v["audio_sha256"],far=v.get("far_expected"),
                           si_snr_db=v["quality"]["si_snr_db"],item_seconds=v["sample_wall_seconds"])
                main[uid,k]=r
                if k=="wm_identity":
                    bank=j(folder/"candidates"/(uid+".json"))
                    assert abs(r["far"]-bank_value(r,bank))<1e-10
                    banks[uid]=bank
                if k=="original":bsrc.append(m)
                qsrc[uid,method]=r
        small=[r for r in self.rows if r["bucket"]=="suite"]
        self.meta["overlap_small_direct"]=sum(r["audio_sha256"]==self.sources.get(r["id"]) for r in bsrc)
        initial=summary([r for r in small if r["kind"]=="wm_identity"])
        for tag,n in [("edits8",328),("quality_libri32",96),("quality_vctk12",36)]:
            folder=base/tag
            if not self.need(folder/"complete.json"):continue
            values=checked(folder,"measurements.jsonl","complete.json","sha256",n)
            for v in values:
                uid=v["id"]
                method=v["method"]
                family="edit" if tag=="edits8" else "quality"
                bits=v.get("watermark")
                if bits:assert bits==info[uid]["watermark"][:10 if method=="Timbre" else 16]
                k=v["condition"]
                r=self.add("suite",tag,Path("suite")/tag/v["file"],v,kind=k,method=method,sp=info[uid]["speaker"],
                       family=family,truth=bits,score=v.get("score"),pred=v.get("prediction"),
                       src=v["sha256"],far=v.get("far_expected"))
                if r["far"] is not None and len(bits)==16:assert abs(r["far"]-bank_value(r,banks[uid]))<1e-10
                if family=="edit" and k=="identity":paired[uid,method]=r
                if family=="quality" and k=="identity":qsrc[uid,method]=r
                if family=="quality" and method=="Original" and k=="encodec":qsrc[uid,"EnCodec"]=r
        results={}
        audits={}
        for sub in ["","sentences/"]:
            f=base/sub/"clone_audit.json"
            if self.need(f):audits[sub]=j(f)["rows"]
        labels={"f5":"F5-TTS","cosy":"CosyVoice","mask":"MaskGCT"}
        for tag in ["f5_8","cosy8","mask8","f5_controls","cosy_controls","mask_controls","sentences/f5_8","sentences/cosy8"]:
            folder=base/tag
            sub="sentences/" if tag.startswith("sentences/") else ""
            alias=tag.split("/")[-1]
            engine=labels[alias.split("_")[0].rstrip("8")]
            f5=alias=="f5_8"
            ctrl=alias.endswith("controls")
            final="decode_completion.json" if f5 else "decode.json"
            if not self.need(folder/final):continue
            n=24 if ctrl else 16
            vals=checked(folder,"results.jsonl",final,"results_sha256" if f5 else "sha256",n)
            waves=checked(folder,"clones.jsonl","completion.json" if f5 else "synthesize.json",
                          "clones_sha256" if f5 else "sha256",n)
            evidence={v["audio"]:v for v in waves}
            assert len(evidence)==n
            for v in vals:
                uid=v["id"]
                source=evidence[v["audio"]]
                assert source["audio_sha256"]==v["audio_sha256"] and v["prompt_sha256"]==source["prompt_sha256"]
                assert v["tts_seed"]==stable_seed(2025,uid+":tts")
                is_pos=ctrl or v.get("positive",False)
                method=v.get("method") or ("VoiceMark" if is_pos else "Original")
                expected=info[uid]["watermark"][:10 if method=="Timbre" else 16] if is_pos else None
                if is_pos:assert expected==v["watermark"]
                ref=paired[uid,method] if ctrl else main[uid,"wm_identity" if is_pos else "original"]
                assert ref["sha256"]==v["prompt_sha256"],(tag,uid,method)
                style="sentence" if sub else "original"
                text={}
                if not ctrl and sub in audits:
                    a=audits[sub][alias+"_"+uid+"_"+str(int(is_pos))]
                    assert a["sha256"]==v["audio_sha256"] and a["target"]==v["target_text"]
                    text=dict(asr=a["text"],edits=a["edits"],words=a["words"],cosine=a["cosine"],
                              top1=(a["nearest"]==uid))
                r=self.add("suite",tag,Path("suite")/tag/v["audio"],v,kind=style,family="clone",method=method,
                           engine=engine,truth=expected,score=v.get("score",v.get("presence_score")),
                           pred=v.get("prediction"),src=v["audio_sha256"],far=v.get("far_expected"),prompt=ref["sha256"],
                           ref_text=v["ref_text"],target=v["target_text"],seed=v["tts_seed"],**text)
                if r["far"] is not None and len(expected)==16:assert abs(r["far"]-bank_value(r,banks[uid]))<1e-10
                clone.append(r)
                results[uid,engine,style,method]=r
        for m in bsrc[:8]:
            uid=m["id"]
            if not any(key[0]==uid for key in results):continue
            case=dict(id=uid,speaker=m["speaker"],truth=m["watermark"],ref=m["ref_text"],target=m["target_text"],
                      clean=main[uid,"original"],marked=main[uid,"wm_identity"],models={})
            for eng in labels.values():
                local=[r for r in clone if r["engine"]==eng and r["id"]==uid]
                if local:case["models"][eng]={key:{r["method"]:r for r in group} for key,group in by_field(local,"kind").items()}
            self.cases.append(case)
        groups=[]
        for eng,model in by_field(clone,"engine").items():
            for style,runs in by_field(model,"kind").items():
                for method,items in by_field(runs,"method").items():
                    metrics=summary(items)
                    if all("words" in r for r in items):
                        total=sum(v["words"] for v in items)
                        edits=sum(v["edits"] for v in items)
                        metrics.update(words=total,edits=edits,wer=edits/total,cosine=avg(items,"cosine"),top1=sum(r["top1"] for r in items))
                    groups.append(dict(engine=eng,style=style,method=method,**metrics))
        edits=[]
        for method,rows in by_field([r for r in self.rows if r["family"]=="edit" and r["method"]!="Original"],"method").items():
            for cond,items in by_field(rows,"kind").items():
                edits.append(dict(method=method,effect=cond,**summary(items)))
        qa=[]
        if self.need(base/"quality.json"):
            self.qa=j(base/"quality.json")["rows"]
            assert len(self.qa)==len({(x["id"],x["method"]) for x in self.qa})==176
            for v in self.qa:
                assert v["original_sha256"]==qsrc[v["id"],"Original"]["sha256"]
                match=qsrc[v["id"],v["method"]]
                assert v["output_sha256"]==match["sha256"]
                match.update(pesq=v["pesq"],stoi=v["stoi"],si_snr_db=v["si_snr_db"])
            for method,items in by_field(self.qa,"method").items():
                assert len(items)==44 and all(math.isfinite(r["pesq"]) and math.isfinite(r["stoi"]) for r in items)
                qa.append(dict(method=method,n=len(items),pesq=avg(items,"pesq"),stoi=avg(items,"stoi"),si=avg(items,"si_snr_db")))
        records=[r for r in self.rows if r["bucket"]=="suite"]
        missing=sum(r["status"]=="no_payload" for r in records)
        self.meta["suite"]=dict(rows=len(records),source=initial,clones=groups,edits=edits,quality=qa,
                 no_payload=missing,only_wave=sum(r["status"]=="signal_only" for r in records),clone_count=len(clone),
                 direct_count=len(small),objective_count=len(self.qa),asr_count=sum("asr" in x for x in clone))
        to_csv(self.out/"quality.csv",self.qa)
        to_csv(self.out/"cloning.csv",groups)
        to_csv(self.out/"edits.csv",edits)
        to_csv(self.out/"suite.csv",records)
        if not self.partial:
            assert len(records)==744 and len(clone)==152 and len(small)==132 and self.meta["suite"]["asr_count"]==80
            assert len(self.cases)==8 and len(groups)==19
            assert len(self.qa)==176 and len(edits)==40

    def save(self):
        if not __debug__:raise RuntimeError("Use normal Python")
        if self.out.exists():raise FileExistsError("Use a new --out directory")
        self.out.mkdir(parents=True)
        for name in SETS:self.trial(name)
        self.suite()
        self.mechanism()
        from lab.scale_report import compile_scale
        compile_scale(self)
        from lab.content_report import compile_content
        compile_content(self)
        from lab.paired_speech import paired_speech
        paired_speech(self)
        from lab.target_balance import compile_targets
        compile_targets(self)
        from lab.format_check import compile_format,write_format_pairs
        compile_format(self)
        from lab.factor_report import compile_factor
        compile_factor(self)
        self.reports()
        from lab.source_split import compile_splits
        compile_splits(self)
        from lab.audioseal_report import compile_audio
        compile_audio(self)
        from lab.matching_controls import compile_matches
        compile_matches(self)
        from lab.registry_report import compile_registry
        compile_registry(self)
        from lab.support_report import compile_support
        compile_support(self)
        from lab.book_size import compile_size
        compile_size(self)
        from lab.thread_report import compile_threads
        compile_threads(self)
        from lab.recheck_suite import compile_recheck
        compile_recheck(self)
        from lab.second_report import compile_second
        compile_second(self)
        from lab.reference_report import compile_reference
        compile_reference(self)
        write_format_pairs(self)
        from lab.consistency import compile_checks
        compile_checks(self)
        from lab.cross_report import compile_report
        self.meta["rechecks"]=compile_report(self.root,self.out,self.full)
        self.meta.update(rows=len(self.rows),groups=dict(Counter(r["bucket"] for r in self.rows)))
        if not self.partial:
            assert self.meta["groups"]==dict(direct=9200,open=7500,suite=744,mechanism=396,expanded=11990,registry=6000)
            assert self.meta["trial_unique"]==6170
            assert self.meta["open"]["dev"]["raw"]["speakers"]==73
            assert not self.issues
        else:self.meta["incomplete"]=self.issues
        dump(self.out/"cases.json",self.cases)
        dump(self.out/"summary.json",self.meta)
        with (self.out/"signals.jsonl").open("w",encoding="utf8",newline="\n") as f:
            for r in self.rows:
                print(json.dumps(r,ensure_ascii=False,separators=(",",":"),allow_nan=False),file=f)
        print("Records",len(self.rows),self.meta["groups"],"files checked",self.files,flush=True)
        print("Included complete sets",list(self.meta["experiments"]),flush=True)
        if self.issues:print("Pending",len(self.issues),"groups")
        for key,v in self.meta["direct"].items():print("Direct",key,v["correct"],v["total"],v["exact"],v["n"])
        for key,sets in self.meta["open"].items():
            for chain,v in sets.items():print("Enrollment",key,chain,v["n"],v["counts"]["demo"],v["counts"]["bit2"])
        return self.meta

if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--records",type=Path,default=ROOT/"records")
    ap.add_argument("--out",type=Path,required=True)
    ap.add_argument("--partial",action="store_true",help="Development: read only finished groups, mark output incomplete")
    ap.add_argument("--full",action="store_true",help="Check hashes of each input, waveform and Opus bitstream")
    a=ap.parse_args()
    if a.partial and a.out.resolve()==ROOT/"data":ap.error("Do not publish a partial run")
    Build(a.records,a.out,a.partial,a.full).save()
