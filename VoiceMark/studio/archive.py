"""Old CSV fields are read-only claims. Never merge them into experiment observations."""
from pathlib import Path
import csv
import hashlib
import json

class Archive:
    def __init__(self,source,signals,rows):
        self.ready=False
        self.changed=set()
        self.by_row={}
        self.stats={}
        self.spots=[]
        header=source/"comparison.json"
        if not header.is_file() or not signals.is_file():return
        with header.open(encoding="utf8") as f:meta=json.load(f)
        h=hashlib.sha256()
        with signals.open("rb") as f:
            for part in iter(lambda:f.read(2**20),b""):h.update(part)
        if h.hexdigest()!=meta["observations_sha256"]:
            raise ValueError("旧表比较与本版索引摘要不一致，请运行核验工具。")
        def load(name):
            with (source/name).open(encoding="utf-8-sig",newline="") as f:
                yield from csv.DictReader(f)
        for item in load("checks.csv"):
            ref=int(item["observation"])
            if not 1<=ref<=len(rows) or ref in self.by_row:
                raise ValueError("旧表关联的记录序号无效。")
            measured=rows[ref-1]
            if not (measured["row"]==ref and measured["id"]==item["id"] and
                    measured["sha256"]==item["new_sha256"] and
                    (measured["pred"] or "")==item["new_pred"] and measured["status"]==item["new_status"]):
                raise ValueError("旧表比较与逐条观测不一致。")
            if item["same_prediction_or_status"]=="False":self.changed.add(ref)
            self.by_row[ref]=item
        self.spots=[int(v["observation"]) for v in load("review-rows.csv")]
        audioseal=[v for v in self.by_row.values() if v["section"]=="suite" and v["run"]=="cosy_controls"
                   and v["method"]=="AudioSeal"]
        self.stats=dict(meta,records=len(self.by_row),differences=len(self.changed),audioseal_history=audioseal,
                        spots=[self.by_row[k] for k in self.spots])
        self.ready=True
