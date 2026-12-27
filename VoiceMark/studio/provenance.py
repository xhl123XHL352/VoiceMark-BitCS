"""Exact file-level lookup. Keep a model output separate from an input or a reused prompt."""
from collections import defaultdict
import csv
import re


def auxiliary(folder,reference,register):
    """Read the compact extra tables. Only stored WAVs with explicit paths are playable."""
    groups=defaultdict(list)
    def note(h,table,uid,condition,path=None):
        if not re.fullmatch("[a-f0-9]{64}",h):
            raise ValueError("复验表中有无效文件摘要")
        if path:
            register(path,h)
        groups[h].append(dict(table=table,id=uid,condition=condition,file=path))
    for family in ("f5-factor-records","audioseal-pairs","audioseal-cosy","mask-matched"):
        name=family+".csv"
        f=folder/name
        if not f.is_file():continue
        with f.open(encoding="utf-8-sig",newline="") as fp:
            for r in csv.DictReader(fp):
                if family=="mask-matched":
                    condition=r["experiment"]+" · "+r["kind"]
                elif family=="audioseal-cosy":
                    condition=r["arm"]+" · 合成线程 "+r["threads"]
                elif family=="audioseal-pairs":
                    condition=r["role"]
                else:
                    condition=r["condition"]
                note(r["sha256"],name,r["id"],condition,r["file"])
                if r.get("prompt"):
                    note(r["prompt"],name,r["id"],condition+" · 提示音",r.get("prompt_file"))
    for uid,records in reference.items():
        for r in records:
            for field,label in (("prepared","保留的提示音"),("aligned","复验新句")):
                note(r[field+"_sha256"],"f5-reference-records.jsonl",uid,r["kind"]+" · "+label,r[field+"_file"])
    return dict(groups)


def lookup(catalog,raw):
    """No fuzzy matching. A parent WAV or compressed corpus source is not a prediction."""
    key=raw.lower()
    if not re.fullmatch("[a-f0-9]{64}",key):
        raise ValueError("请提供一个完整的 SHA-256。")
    from lab.consistency import detector
    main=[]
    linked=[]
    for r in catalog.rows:
        if r["sha256"]==key:
            observation={k:r[k] for k in ("row","id","bucket","corpus","kind","method","engine","chain",
                                           "file","status","truth","pred","score")}
            main.append(dict(observation,detector=detector(r)))
        for field in ("source_sha256","prompt","control_wave","upper_wave"):
            if r.get(field)==key:
                linked.append(dict(row=r["row"],id=r["id"],field=field))
    examples=[v["key"] for v in catalog.examples if v["sha256"]==key]
    extra=catalog.auxiliary.get(key,[])
    # listen() restricts paths to known files; it checks the bytes before returning a positive result.
    wav=catalog.listen(key)
    probe=getattr(catalog,"readback",{})
    row=probe.get("waves",{}).get(key)
    readback=None
    if row:
        details=probe["focus"]
        if not set(row["rows"])<={v["row"] for v in main}:raise ValueError("复验索引与文件摘要不一致")
        readback=dict(sample=row,configurations=probe["configurations"],n=probe["n"],utterances=probe["utterances"],
                      groups=probe["groups"],matched=probe["matched"],focus=details if details["sha256"]==key else None)
    return dict(sha256=key,found=bool(main or linked or extra or examples),readback=readback,
                verified_bytes=len(wav) if wav is not None else None,
                observations=main,links=linked,extra=extra,samples=examples)
