"""Descriptive check of target reuse, computed from the second round of measured F5 outputs."""
from collections import defaultdict
from statistics import fmean

def compile_targets(build):
    from lab.summarize import to_csv
    blocks=defaultdict(list)
    for r in build.rows:
        if r["bucket"]=="expanded" and r["truth"] is not None:
            blocks[r["corpus"],r["kind"]].append(r)
    if not blocks:
        assert build.partial
        return
    detail=[]
    overview=[]
    for (corpus,kind),rows in blocks.items():
        groups=defaultdict(list)
        for row in rows:groups[row["target"]].append(row)
        cells=[]
        for text,part in groups.items():
            value=dict(corpus=corpus,kind=kind,target=text,
                       target_ids=len({r["target_id"] for r in part}),
                       n=len(part),recovered=sum(r["errors"]==0 and r["score"]>=.01 for r in part),
                       rows=" ".join(str(r["row"]) for r in part))
            cells.append(value)
        detail.extend(cells)
        most=max(cells,key=lambda v:v["n"])
        n=len(rows)
        successes=sum(v["recovered"] for v in cells)
        row_rate=successes/n
        text_rate=fmean(v["recovered"]/v["n"] for v in cells)
        overview.append(dict(corpus=corpus,kind=kind,n=n,
            target_ids=len({v["target_id"] for v in rows}),distinct=len(cells),
            repeated=sum(v["n"]>1 for v in cells),most=most["n"],example=most["target"],
            recovered=successes,per_recording=row_rate,per_text=text_rate,
            difference_pp=100*(text_rate-row_rate)))
    build.meta["target_balance"]=overview
    # Use exact target strings for grouping. Escape formula prefixes only in the spreadsheet view.
    def simple(rows,key):
        return [{**r,key:("'"+r[key] if r[key].startswith(("=","+","-","@","\t","\r")) else r[key])} for r in rows]
    to_csv(build.out/"f5-target-usage.csv",simple(detail,"target"))
    to_csv(build.out/"f5-target-balance.csv",simple(overview,"example"))
