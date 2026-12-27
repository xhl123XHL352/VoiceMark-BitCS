"""Matched 16 kHz wideband PESQ, STOI and demeaned SI-SNR on exactly 44 x 4 outputs."""
from pathlib import Path
import sys,ctypes,os,argparse,json,math
import numpy as np
import soundfile as sf
from pystoi import stoi

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"core"))
from vmkit.common import digest,read_jsonl,dump
from vmkit.metrics import quality
LIB=ROOT/"labpack/wb.dll"
DLL_SHA="8be4b29f8e7da74a859010878bce9c539ee0d11d791645250c4aca9fe016015f"

def build_pesq():
    if os.name=="nt" and LIB.is_file():
        if digest(LIB)!=DLL_SHA:raise ValueError("PESQ library digest mismatch")
        dll=ctypes.CDLL(str(LIB))
        func=dll.wb_16k
        func.restype=ctypes.c_float
        func.argtypes=[ctypes.c_int,ctypes.c_void_p,ctypes.c_void_p]
        def metric(x,y):
            scale=max(np.max(np.abs(x)),np.max(np.abs(y)))
            if not scale:raise ValueError("Silence")
            a,b=[np.ascontiguousarray(s/scale,dtype="float32") for s in (x,y)]
            return float(func(len(a),a.ctypes.data,b.ctypes.data))
        return "PESQ 0.0.4 C backend wb_16k "+DLL_SHA,metric
    from pesq import pesq
    return "pesq 0.0.4 wb",lambda x,y:float(pesq(16000,x,y,"wb"))

def samples(p,expected):
    if digest(p)!=expected:raise ValueError("Input digest mismatch "+str(p))
    x,sr=sf.read(p,dtype="float32")
    if not (sr==16000 and x.ndim==1 and np.isfinite(x).all()):raise ValueError(str(p))
    return x

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--runs",type=Path,required=True)
    a=ap.parse_args()
    if (a.runs/"FROZEN.json").exists():raise ValueError("Use a fresh experiment folder")
    source,metric=build_pesq()
    rows=[]
    for name,num in [("libri32",32),("vctk12",12)]:
        base=a.runs/name
        orig={(r["id"],r["condition"]):r for r in read_jsonl(base/"results.jsonl")}
        extra=a.runs/("quality_"+name)
        add={(r["id"],r["method"],r["condition"]):r for r in read_jsonl(extra/"measurements.jsonl")}
        ids=[r[0] for r in orig if r[1]=="original"]
        assert len(set(ids))==num
        for uid in ids:
            clean=orig[uid,"original"]
            p=base/clean["audio"]
            x=samples(p,clean["audio_sha256"])
            for method,item in [("VoiceMark",orig[uid,"wm_identity"]),("SpeechTokenizer",orig[uid,"codec_reconstruction"]),
                                ("AudioSeal",add[uid,"AudioSeal","identity"]),("EnCodec",add[uid,"Original","encodec"])]:
                q=base/item["audio"] if "audio" in item else extra/item["file"]
                h=item.get("audio_sha256") or item["sha256"]
                y=samples(q,h)
                n=min(len(x),len(y))
                u,v=x[:n].astype("float64"),y[:n].astype("float64")
                val=metric(u,v)
                if not math.isfinite(val) or val<=0:raise ValueError("PESQ failed: "+uid)
                rows.append(dict(corpus=name,id=uid,method=method,reference=p.relative_to(a.runs).as_posix(),
                     output=q.relative_to(a.runs).as_posix(),original_sha256=clean["audio_sha256"],output_sha256=h,
                     pesq=val,stoi=float(stoi(u,v,16000,extended=False)),**quality(x,y)))
            print(uid,len(rows),flush=True)
    assert len(rows)==176
    dump(a.runs/"quality.json",dict(rows=rows,implementation=source,sample_rate=16000,
                                    code_sha256=digest(Path(__file__))))
if __name__=="__main__":main()
