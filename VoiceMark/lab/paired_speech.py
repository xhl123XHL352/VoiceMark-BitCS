"""Post-hoc overlap of exact recovery with independent transcript and speaker checks.

This is a lookup on the same F5 outputs, not an additional model result. A matched,
unmarked continuation serves as the comparison, generated with the same target and seed.
"""
from collections import defaultdict
import math

def collect(name,kind,items):
    n=len(items)
    picked=sum(r["verified"] for r in items)
    exact=sum(r["text_exact"] for r in items)
    exact_before=sum(r["control_text_exact"] for r in items)
    speaker=[r["speaker_hit"] for r in items if r["speaker_hit"] is not None]
    assert len(speaker)==(0 if name=="mandarin" else n)
    ok=sum(r["proxy"] for r in items)
    both=sum(r["joint"] for r in items)
    ref=sum(r["units"] for r in items)
    return dict(corpus=name,kind=kind,n=n,verified=picked,text_exact=exact,speaker_hit=sum(speaker) if speaker else None,
           proxy=ok,joint=both,hit_without_proxy=picked-both,miss_in_proxy=ok-both,neither=n-picked-ok+both,
           control_text_exact=exact_before,control_proxy=sum(r["control_proxy"] for r in items),
           text_lost=sum(r["control_text_exact"] and not r["text_exact"] for r in items),
           text_gained=sum(not r["control_text_exact"] and r["text_exact"] for r in items),
           units=ref,control_edits=sum(r["control_edits"] for r in items),
           edits=sum(r["edits"] for r in items),
           mean_cosine_delta=math.fsum(r["cosine_delta"] for r in items)/n)

def paired_speech(build):
    from lab.summarize import to_csv
    generated=[x for x in build.rows if x["bucket"]=="expanded" and "asr_metric" in x]
    if not generated:
        assert build.partial
        return
    controls={r["id"]:r for r in generated if r["kind"]=="clean"}
    items=[];groups=defaultdict(list);merged=defaultdict(list)
    for r in generated:
        if r["kind"]=="clean":continue
        u=controls[r["id"]]
        assert u["truth"] is None and r["truth"] is not None and r["family"]==u["family"]
        assert all(r[k]==u[k] for k in ("id","corpus","speaker","target_id","target","ref_text","seed",
                                       "asr_ref","asr_metric","asr_units"))
        yes=r["pred"]==r["truth"] and r["score"]>=.01
        text=r["asr_edits"]==0
        before=u["asr_edits"]==0
        proxy=text and r["camp_hit"] is not False
        control=before and u["camp_hit"] is not False
        r.update(control_row=u["row"],control_wave=u["sha256"],speech_check=proxy,
                 recovered=yes,recovered_and_checked=proxy and yes)
        entry=dict(id=r["id"],corpus=r["corpus"],kind=r["kind"],row=r["row"],control_row=u["row"],
                   sha256=r["sha256"],control_sha256=u["sha256"],seed=r["seed"],target_id=r["target_id"],
                   verified=yes,text_exact=text,speaker_hit=r["camp_hit"],proxy=proxy,joint=yes and proxy,
                   control_text_exact=before,control_speaker_hit=u["camp_hit"],control_proxy=control,
                   units=r["asr_units"],control_edits=u["asr_edits"],edits=r["asr_edits"],
                   cosine_delta=r["camp_cosine"]-u["camp_cosine"])
        items.append(entry)
        groups[r["corpus"],r["kind"]].append(entry)
        if r["family"]=="f5pair":merged["all","marked"].append(entry)
        elif r["corpus"].startswith("dev-"):merged["dev",r["kind"]].append(entry)
    if not build.partial:
        assert len(items)==6460 and len(controls)==5530 and len(groups)==8
    stats=[collect(name,kind,v) for (name,kind),v in merged.items()
            if len({z["corpus"] for z in v})==2]
    stats.extend(collect(name,kind,v) for (name,kind),v in groups.items())
    build.meta["content"]["paired"]=dict(groups=stats,comparisons=len(items),controls=len(controls))
    to_csv(build.out/"speech-paired.csv",stats)
    to_csv(build.out/"speech-paired-rows.csv",items)
