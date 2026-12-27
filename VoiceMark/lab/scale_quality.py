"""Describe F5 waveforms before int16 export. Keep every measured observation."""
from collections import defaultdict
import math
from lab.trial import DIRECT

def fullscale(build,data):
    from lab.summarize import to_csv
    cohorts=defaultdict(list)
    flagged=set()
    for row in data:
        n=row["fullscale_samples"]
        assert 0<=n<=row["generated_samples"] and math.isfinite(row["float_peak"])
        assert (n>0)==(row["float_peak"]>=1.)
        if n:flagged.add(row["id"])
        cohorts[row["corpus"]].append(row)
    report=[];strata=[]
    for name,rows in cohorts.items():
        ids={r["id"] for r in rows}
        worst=max(rows,key=lambda r:r["fullscale_samples"]/r["generated_samples"])
        report.append(dict(corpus=name,outputs=len(rows),flagged=sum(v["fullscale_samples"]>0 for v in rows),
                           samples=sum(v["generated_samples"] for v in rows),
                           fullscale_samples=sum(v["fullscale_samples"] for v in rows),
                           prompts=len(ids),sets_any=len(ids&flagged),max_float_peak=max(v["float_peak"] for v in rows),
                           largest_fraction=worst["fullscale_samples"]/worst["generated_samples"],worst_row=worst["row"],
                           batches_gt_one=sum(v["batches"]>1 for v in rows),
                           shortened_prompts=sum(v["clipped_prompt"] for v in rows),
                           read_flags=sum(bool(v["flags"]) for v in rows)))
        # Keep or group together all paired outputs for each prompt, never just the best branch.
        for label,group in (("none",ids-flagged),("any",ids&flagged)):
            types=("clean","marked") if name in DIRECT else ("clean","unknown","registered")
            for kind in types:
                subset=[r for r in rows if r["id"] in group and r["kind"]==kind]
                assert len(subset)==len(group)
                marked=kind!="clean"
                strata.append(dict(corpus=name,group=label,kind=kind,n=len(subset),
                           fullscale=sum(v["fullscale_samples"]>0 for v in subset),
                           above=sum(v["score"]>=.01 for v in subset),
                           exact=sum(v["pred"]==v["truth"] for v in subset) if marked else None,
                           bit_correct=sum(16-v["errors"] for v in subset) if marked else None,
                           bit_total=16*len(subset) if marked else None))
    build.meta["scale"]["level_check"]=dict(groups=report,strata=strata)
    to_csv(build.out/"f5-levels.csv",report)
    to_csv(build.out/"f5-peak-subsets.csv",strata)
