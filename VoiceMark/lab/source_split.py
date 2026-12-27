"""Report LibriSpeech results by the actual prompt split, preserving the fixed protocols."""
from collections import Counter
from pathlib import Path
from lab.trial import manifest
from vmkit.common import digest
ROOT=Path(__file__).resolve().parents[1]

def compile_splits(build):
    from lab.summarize import to_csv
    manifest_rows=manifest("libri")
    inputs={r["id"]:r for r in manifest_rows}
    source={k:r["source"].removeprefix("LibriSpeech-") for k,r in inputs.items()}
    membership=Counter(source.values())
    assert membership=={"test-clean":2513,"test-other":87}
    design=[]
    for name in sorted(membership):
        group=[r for r in manifest_rows if source[r["id"]]==name]
        speakers=sorted({v["speaker"] for v in group})
        targets=Counter(source[v["target_id"]] for v in group)
        design.append(dict(split=name,n=len(group),speakers=speakers,
                           text_clean=targets["test-clean"],text_other=targets["test-other"]))
    observed=[]
    for row in build.rows:
        if row["bucket"] not in ("direct","expanded") or row["corpus"]!="libri":continue
        uid=row["id"]
        row["libri_split"]=source[uid]
        if row["bucket"]=="expanded":
            assert inputs[uid]["target_id"]==row["target_id"]
            row["sentence_split"]=source[row["target_id"]]
        observed.append(row)
    if not observed:
        assert build.partial
        return
    summary=[]
    for bucket in ["direct","expanded"]:
        part=[r for r in observed if r["bucket"]==bucket]
        if not part:
            assert build.partial
            continue
        for grp in design:
            name=grp["split"]
            pair=[r for r in part if r["libri_split"]==name]
            clean={r["id"]:r for r in pair if r["kind"]=="clean"}
            marked={r["id"]:r for r in pair if r["kind"]=="marked"}
            assert set(clean)==set(marked) and len(clean)==grp["n"]==len(pair)//2
            pos=list(marked.values())
            assert all(r["errors"] is not None for r in pos)
            summary.append(dict(bucket=bucket,split=name,n=len(pos),speakers=len(grp["speakers"]),
              correct=sum(16-r["errors"] for r in pos),total=16*len(pos),exact=sum(r["errors"]==0 for r in pos),
              recovered=sum(r["errors"]==0 and r["score"]>=.01 for r in pos),
              clean_over=sum(r["score"]>=.01 for r in clean.values()),marked_over=sum(r["score"]>=.01 for r in pos)))
    to_csv(build.out/"libri-split.csv",summary)
    build.meta["libri_split"]=dict(manifest=digest(ROOT/"lab/libri.jsonl"),design=design,summary=summary)
