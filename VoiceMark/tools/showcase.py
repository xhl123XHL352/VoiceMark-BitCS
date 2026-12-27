"""Copy a small set of exact WAVs for Git checkouts. No prediction or synthesis is performed."""
from pathlib import Path
import shutil,sys,json,argparse,hashlib
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"core")]
from vmkit.common import digest,read_jsonl
from lab.trial import read

def select(folder):
    rows=read_jsonl(folder/"signals.jsonl")
    stats=read(folder/"summary.json")
    picks={}
    def add(r,why):
        h=r["sha256"]
        if h not in picks:picks[h]=dict(sha256=h,row=r["row"],file=r["file"],use=why)
    for case in read(folder/"cases.json"):
        add(case["clean"],"source")
        add(case["marked"],"source")
        for model,formats in case["models"].items():
            for style,pair in formats.items():
                for method,r in pair.items():
                    if method in ("Original","VoiceMark"):add(r,"clone")
    for group in stats.get("thread_checks",{}).get("cases",{}).values():
        for v in group:
            for file,h in [(v["file"],v["sha256"]),(v["prompt_file"],v["prompt"])]:
                add(dict(sha256=h,file=file,row=None),"MaskGCT repeat")
    factor=stats.get("factor",{})
    for name in factor.get("examples",[]):
        for case in factor["cases"][name]:
            add(dict(sha256=case["sha256"],file=case["file"],row=None),"F5 text factors")
        add(rows[case["source_row"]-1],"F5 text factor prompt")
    for condition in stats.get("support",{}).get("groups",{}).values():
        for group in condition.values():
            for case in group["cases"].values():
                add(rows[case["row"]-1],"Classification weight review")
    controls=stats.get("audio_controls",{})
    for v in controls.get("paired",{}).get("examples",[]):
        add(dict(sha256=v["sha256"],file=v["file"],row=None),"AudioSeal candidate")
    for group in controls.get("cosy",{}).get("cases",{}).values():
        for v in group:
            for file,h in [(v["file"],v["sha256"]),(v["prompt_file"],v["prompt"])]:
                add(dict(sha256=h,file=file,row=None),"AudioSeal CosyVoice")
    for group in stats.get("registry",{}).get("groups",{}).values():
        for row in group["examples"].values():add(row,"100 labels")
    if stats.get("reference"):
        focus=set(stats["reference"]["examples"].values())
        for v in read_jsonl(folder/"f5-reference-records.jsonl"):
            if v["id"] in focus:
                add(rows[v["row"]-1],"Full transcript continuation")
                add(rows[v["prompt_row"]-1],"Original reference")
                for k in ("prepared","aligned"):
                    add(dict(sha256=v[k+"_sha256"],file=v[k+"_file"],row=None),"Reference alignment "+k)
    from studio.mandarin import showcase
    for row in showcase(rows):
        add(row,"Mandarin transcription outliers and same-sentence controls")
    from studio.archive import Archive
    old=Archive(ROOT/"validation/archive",folder/"signals.jsonl",rows)
    if old.ready:
        for number in sorted(old.changed.union(old.spots)):
            add(rows[number-1],"historical comparison")
    for row in rows:
        if row["id"] in ("2300-131720-0041","p268_327") and row["bucket"]=="direct":
            add(row,"consistency")
    for b in stats["open"].values():
        for info in b.values():
            for r in info["examples"].values():
                add(r,"attribution")
                if "prompt_row" in r:add(rows[r["prompt_row"]-1],"F5 reference")
    affected={v["id"] for b in stats["open"].values() for info in b.values() for v in info["examples"].values()}
    # Keep all three raw conditions whenever either rule missed an enrolled source
    # or the proposed matching rule still accepts an unmarked / unknown example.
    near={(v["corpus"],v["id"]) for stages in stats["open"].values()
          for info in stages.values() if (v:=info["examples"].get("near_unknown"))}
    for r in rows:
        if (r["bucket"]=="open" or r["family"]=="f5trio") and (r["corpus"],r["id"]) in near:
            add(r,"Complete same-source attribution group")
    english=[r for r in rows if r["bucket"]=="open" and r["corpus"] in ("dev-clean","dev-other") and r["chain"]=="raw"]
    focus={r["id"] for r in english if (r["kind"]=="registered" and
           (r["truth"]!=r["old"] or r["truth"]!=r["new"])) or (r["kind"]!="registered" and r["new"])}
    for r in english:
        if r["id"] in focus:add(r,"English attribution errors and paired controls")
    src={r["id"] for r in rows if r["bucket"]=="suite" and r["family"]=="clone"}
    for v in rows:
        if v["bucket"]=="open" and v["kind"]=="clean" and v["chain"]=="raw" and v["id"] in affected:add(v,"attribution input")
        if v["bucket"]=="suite" and v["id"] in src and v["family"]=="edit" and v["kind"]=="identity":add(v,"spectra")
    for name in ("libri","vctk"):
        for test in (True,False):
            main=next(v for v in rows if v["bucket"]=="direct" and v["corpus"]==name and v["kind"]=="marked" and (v["errors"]==0)==test)
            add(main,"direct")
            add(next(r for r in rows if r["bucket"]=="direct" and r["id"]==main["id"] and r["kind"]=="clean"),"direct")
            chosen=next((v for v in rows if v["bucket"]=="expanded" and v["corpus"]==name and
                     v["kind"]=="marked" and (v["errors"]==0)==test),None)
            if chosen:
                for row in rows:
                    if row["bucket"]=="expanded" and row["id"]==chosen["id"]:
                        add(row,"F5 extension")
                        add(rows[row["prompt_row"]-1],"F5 reference")
    # Include examples from all four joint outcomes, with both the prompt and the unmarked continuation.
    for ok in (False,True):
        for verified in (False,True):
            item=next((v for v in rows if v.get("speech_check") is ok and v.get("recovered") is verified),None)
            if item:add(item,"speech and payload")
    changed=[v for v in rows if "upper_wave" in v]
    for condition in (lambda v:True,lambda v:v["upper_edits"]>v["asr_edits"],
                 lambda v:v["upper_edits"]<v["asr_edits"],
                 lambda v:v["upper_pred"]==v["truth"] and v["upper_score"]>=.01 and not v.get("recovered")):
        matched=next((v for v in changed if condition(v)),None)
        if matched:
            for v in changed:
                if v["id"]==matched["id"]:add(v,"F5 text format")
    for v in stats.get("second_asr",{}).get("groups",[]):
        add(rows[v["example"]-1],"English transcript comparison")
    for row in rows:
        if (row["bucket"]=="expanded" and row["family"]=="f5pair" and row["kind"]=="marked"
            and row["pred"]==row["truth"] and row["score"]<.01):
            add(row,"Exact payload below the detection threshold")
    for row in rows:
        if row["bucket"]=="expanded" and row["sha256"] in picks:
            add(rows[row["prompt_row"]-1],"reference")
            if "control_row" in row:
                clean=rows[row["control_row"]-1]
                add(clean,"matched unwatermarked continuation")
                add(rows[clean["prompt_row"]-1],"unmarked prompt")
    for v in changed:
        if v["sha256"] in picks:add(dict(sha256=v["upper_wave"],file=v["upper_file"],row=None),"F5 all caps")
    for v in stats.get("second_asr",{}).get("groups",[]):
        assert v["example_wave"] in picks
    missing=next((r for r in rows if r["status"]=="no_payload"),None)
    if missing:add(missing,"no payload")
    for r in rows:
        if r["bucket"]=="mechanism" and r["id"]=="4507-16021-0051":add(r,"intervention")
    # Keep both takes for every payload assigned at least three times.
    from collections import Counter
    counts=Counter(r["truth"] for r in rows if r["bucket"]=="direct" and r["kind"]=="marked")
    used={r["id"] for r in rows if r["bucket"]=="direct" and counts[r["truth"]]>=3}
    for r in rows:
        if r["bucket"]=="direct" and r["id"] in used:add(r,"Repeated direct payload")
    return list(picks.values())

def create(folder,records,target):
    if not read(folder/"summary.json")["complete"]:raise ValueError("Need complete data")
    wanted=select(folder)
    target.mkdir(parents=True,exist_ok=False)
    for item in wanted:
        p=records/item["file"]
        assert p.resolve().is_relative_to(records.resolve()) and digest(p)==item["sha256"]
        output=target/(item["sha256"]+".wav")
        shutil.copyfile(p,output)
        item["bytes"]=output.stat().st_size
        assert digest(output)==item["sha256"]
    with (target/"index.json").open("x",encoding="utf8",newline="\n") as f:
        print(json.dumps(wanted,ensure_ascii=False,indent=2),file=f)
    print("Selected",len(wanted),sum(q["bytes"] for q in wanted),"bytes")

if __name__=="__main__":
    if not __debug__:raise SystemExit("Do not pass -O")
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--data",type=Path,default=ROOT/"data")
    ap.add_argument("--records",type=Path,default=ROOT/"records")
    ap.add_argument("--out",type=Path,default=ROOT/"samples/showcase")
    a=ap.parse_args()
    create(a.data,a.records,a.out)
