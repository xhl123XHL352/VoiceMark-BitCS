"""Read-only access to published, locally verifiable experiment records."""
from pathlib import Path
import json,csv,io,hashlib,re
from studio.environment import ROOT

DATA=ROOT/"data"
RECORDS=ROOT/"records"
ARCHIVE=ROOT/"validation/archive"

def load_json(p,default=None):
    return json.loads(p.read_text(encoding="utf-8-sig")) if p.is_file() else default

class Catalog:
    def __init__(self):
        self.examples=load_json(ROOT/"samples/index.json",[])
        self.summary=load_json(DATA/"summary.json",{})
        from client.check import BITS
        extra=load_json(ROOT/"tests/fixtures/origin.json")
        self.acceptance=(dict(id=Path(extra["member"]).stem,unknown=BITS,sha256=extra["sha256"])
                         if extra and (ROOT/"tests/fixtures/fresh.flac").is_file() else None)
        self.cases=load_json(DATA/"cases.json",[])
        self.rows=[]
        self.by_hash={}
        for x in self.examples:
            self.by_hash[x["sha256"]]=ROOT/"samples"/(x["key"]+".wav")
        # Demo inputs can have exactly the same SHA-256 as an experimental WAV.
        # Preserve independent access when the large recording volume is omitted.
        fixtures=dict(self.by_hash)
        def register(file,h):
            path=Path(file)
            if path.is_absolute() or path.drive or ":" in file or ".." in path.parts or path.suffix.lower()!=".wav":
                raise ValueError("Unexpected evidence path")
            if not re.fullmatch("[a-f0-9]{64}",h):raise ValueError("Invalid evidence digest")
            self.by_hash[h]=RECORDS/path
        for group in self.summary.get("thread_checks",{}).get("cases",{}).values():
            for entry in group:
                register(entry["file"],entry["sha256"])
                register(entry["prompt_file"],entry["prompt"])
        for group in self.summary.get("factor",{}).get("cases",{}).values():
            for case in group:register(case["file"],case["sha256"])
        controls=self.summary.get("audio_controls",{})
        for entry in controls.get("paired",{}).get("examples",[]):
            register(entry["file"],entry["sha256"])
        for group in controls.get("cosy",{}).get("cases",{}).values():
            for entry in group:
                register(entry["file"],entry["sha256"])
                register(entry["prompt_file"],entry["prompt"])
        if (DATA/"signals.jsonl").is_file():
            with (DATA/"signals.jsonl").open(encoding="utf8") as f:
                for s in f:
                    v=json.loads(s)
                    register(v["file"],v["sha256"])
                    if "upper_file" in v:register(v["upper_file"],v["upper_wave"])
                    self.rows.append(v)
        self.reference={}
        if self.summary.get("reference"):
            with (DATA/"f5-reference-records.jsonl").open(encoding="utf8") as f:
                for line in f:
                    v=json.loads(line)
                    self.reference.setdefault(v["id"],[]).append(v)
        from studio.provenance import auxiliary
        self.auxiliary=auxiliary(DATA,self.reference,register)
        self.readback=load_json(ROOT/"validation/readback/summary.json",{})
        from studio.archive import Archive
        self.archive=Archive(ARCHIVE,DATA/"signals.jsonl",self.rows)
        self.compact={h:f for h,f in fixtures.items() if f.is_file()}
        selection=ROOT/"samples/showcase"
        for r in load_json(selection/"index.json",[]):
            h=r["sha256"]
            if h in self.by_hash and re.fullmatch("[a-f0-9]{64}",h):
                p=selection/(h+".wav")
                if p.is_file():self.compact.setdefault(h,p)
        self.ready=bool(self.rows)
        self.has_audio=(RECORDS/"suite").is_dir() or (RECORDS/"trials").is_dir()

    def fixture(self):
        if not self.acceptance:return None
        wav=(ROOT/"tests/fixtures/fresh.flac").read_bytes()
        if hashlib.sha256(wav).hexdigest()!=self.acceptance["sha256"]:
            raise ValueError("验收录音摘要不符。")
        return wav

    def listen(self,key):
        path=self.by_hash.get(key)
        if not path or not path.is_file():path=self.compact.get(key)
        if not path or not path.is_file():return None
        p=path.resolve()
        if not p.is_relative_to(RECORDS.resolve()) and not p.is_relative_to((ROOT/"samples").resolve()):return None
        b=p.read_bytes()
        if hashlib.sha256(b).hexdigest()!=key:raise ValueError("该音频的文件摘要与实验记录不符。")
        return b

    def search(self,args):
        bucket=args.get("bucket","all")
        requested=args.get("q","").strip()
        target=requested[1:] if requested.startswith("=") else None
        query=requested.casefold()[:90]
        assigned=requested[3:].strip() if requested[:3].lower()=="wm=" else None
        flt={k:args[k] for k in ("corpus","kind","chain","engine","method","family","libri_split","sentence_split") if args.get(k)}
        which=args.get("show","all")
        def ok(r):
            if bucket!="all" and r["bucket"]!=bucket:return False
            if any(r.get(k)!=v for k,v in flt.items()):return False
            if which=="archive" and r["row"] not in self.archive.changed:return False
            if which=="available" and r["sha256"] not in self.compact:return False
            if which in ("format","fewer","more","lost"):
                if "upper_wave" not in r:return False
                if which=="fewer" and r["asr_edits"]>=r["upper_edits"]:return False
                if which=="more" and r["asr_edits"]<=r["upper_edits"]:return False
                if which=="lost" and not (r["truth"]==r["upper_pred"] and r["upper_score"]>=.01 and not r.get("recovered")):return False
            if which=="joint" and not r.get("recovered_and_checked"):return False
            if which=="recovered_only" and not (r.get("recovered") and not r.get("speech_check")):return False
            if which=="speech_only" and not (r.get("speech_check") and not r.get("recovered")):return False
            if which=="below_gate" and not (r["bucket"]=="expanded" and r["family"]=="f5pair"
                 and r["kind"]=="marked" and r["truth"]==r["pred"] and r["score"]<.01):return False
            if which=="fullscale" and not r.get("fullscale_samples"):return False
            if which=="asr" and not r.get("asr_edits",0):return False
            if which=="asr_disagree" and r.get("alt_same") is not False:return False
            if which=="upper_disagree" and r.get("upper_alt_same") is not False:return False
            if which=="camp" and r.get("camp_hit") is not False:return False
            if which=="error" and (r["truth"] is None or r["pred"]==r["truth"]):return False
            if which=="missing" and r["status"]!="no_payload":return False
            if which=="gate" and (r["score"] is None or r["score"]<.01):return False
            if which=="change" and (r.get("old")==r.get("new") or "result" not in r):return False
            if which=="false" and (r.get("result")!="wrong"):return False
            if assigned is not None:return bool(assigned) and r["truth"]==assigned
            if target is not None:return bool(target) and r["bucket"]=="expanded" and r.get("target")==target
            if query:
                return any(query in str(r.get(k) or "").casefold() for k in
                     ("id","speaker","method","kind","pred","truth","sha256","upper_wave","upper_pred","engine","corpus","case","row","libri_split","sentence_split"))
            return True
        return [r for r in self.rows if ok(r)]

    def assignments(self):
        """Expose measured pairs without aggregating duplicate payloads on the server."""
        clean={r["id"]:r for r in self.rows if r["bucket"]=="direct" and r["kind"]=="clean"}
        pairs=[]
        for r in self.rows:
            if r["bucket"]!="direct" or r["kind"]!="marked":continue
            other=clean[r["id"]]
            if other["source_sha256"]!=r["source_sha256"]:raise ValueError("直接检测输入不一致。")
            brief={k:r[k] for k in ("row","id","corpus","speaker","truth","pred","source_sha256","sha256")}
            pairs.append(dict(**brief,clean_row=other["row"],clean_sha256=other["sha256"]))
        return pairs

    def readings(self,corpus,chain):
        """Emit unassigned observations. Match rules and aggregate counts stay off this path."""
        groups={"dev":("dev-clean","dev-other"),"dev-clean":("dev-clean",),
                "dev-other":("dev-other",),"mandarin":("mandarin",),"open":("open",),"vctk100":("vctk100",)}
        if corpus not in groups or chain not in ("raw","opus","f5"):
            raise ValueError("未知的录音组或处理条件。")
        bucket="expanded" if chain=="f5" else "registry" if corpus=="vctk100" else "open"
        columns=("row","corpus","id","speaker","kind","source_sha256","sha256","truth","pred","score")
        return [{k:r[k] for k in columns} for r in self.rows if r["bucket"]==bucket
                and r["chain"]==chain and r["corpus"] in groups[corpus]
                and (bucket!="expanded" or r["family"]=="f5trio")]

    def facets(self,bucket):
        rows=[r for r in self.rows if bucket=="all" or r["bucket"]==bucket]
        return {k:list(dict.fromkeys(r[k] for r in rows if r.get(k))) for k in ("corpus","family","method","engine","kind","chain","libri_split","sentence_split")}

    def page(self,args):
        start=max(0,int(args.get("start","0")))
        n=max(1,min(100,int(args.get("limit","12"))))
        matches=self.search(args)
        return dict(total=len(matches),start=start,limit=n,rows=matches[start:start+n])

    def export(self,args):
        rows=self.search(args)
        buf=io.StringIO(newline="")
        cols=list(dict.fromkeys(k for row in self.rows for k in row.keys()))
        w=csv.DictWriter(buf,cols)
        w.writeheader()
        for row in rows:
            w.writerow({k:"'"+v if isinstance(v,str) and v.startswith(("=","+","-","@","\t","\r")) else v for k,v in row.items()})
        return buf.getvalue().encode("utf-8-sig")
