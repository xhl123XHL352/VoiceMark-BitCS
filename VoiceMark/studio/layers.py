"""Interactive inference-only RVQ comparisons. All inputs use the same parsed 16 kHz PCM."""
import secrets,time
from pathlib import Path
import numpy as np
import torch
from studio.engine import stamp
from studio.signal import InputError,parse,pcm,sha
from studio.decision import validate_bits
from studio.replica import ACOUSTIC,class_ids

def options(fields):
    if set(fields)!={"bits","levels"}:
        raise InputError("分层对照只接受水印编号和八个层开关。")
    bits,switches=fields["bits"],fields["levels"]
    try:validate_bits(bits)
    except ValueError as err:raise InputError(str(err)) from err
    if not isinstance(switches,str) or len(switches)!=8 or set(switches)-set("01"):
        raise InputError("请按第 1 至 8 层的顺序，用八位 0 或 1 表示写入位置。")
    return bits,[i for i,b in enumerate(switches) if b=="1"]

def trace(index,code,changed):
    # Root mean square along the 1024 latent channels, for every time frame.
    raw=code[0].detach().cpu().numpy().astype("float64")
    delta=changed[0].detach().cpu().numpy().astype("float64")-raw
    def energy(x):
        per_frame=np.mean(x*x,axis=0)
        return float(np.sqrt(np.mean(per_frame))),np.sqrt(per_frame).tolist()
    before,source=energy(raw)
    update,added=energy(delta)
    return dict(layer=index+1,rvq_index=index,kind="semantic" if index==0 else "acoustic",
                input_rms=before,update_rms=update,input_by_frame=source,update_by_frame=added)

@torch.inference_mode()
def run(engine,raw,fields,notify=lambda phase:None):
    bits,active=options(fields)
    with engine.lock:
        started=time.perf_counter()
        notify("read")
        x,source,info=parse(raw)
        model=engine.replica
        result=dict(id=secrets.token_hex(8),action="layers",time=stamp(),source=info,model=engine.about,
                    tracks=[],payload=bits,write_indices=class_ids(bits))
        notify("quantize")
        parts=model.features(x)
        updates=model.changes(parts,bits,include_semantic=True)
        details=dict(code_sha256=sha(Path(__file__).read_bytes()),mask=fields["levels"],shape=list(parts[0].shape),
                     scope="inference_only",layers=[trace(i,v,updates[i]) for i,v in enumerate(parts)])
        result["intervention"]=details
        tracks=result["tracks"]
        tracks.append(engine.inspect(x,source,"source",None))
        notify("reconstruct")
        for name,indices in (("reconstructed",[]),("marked",list(ACOUSTIC)),("selected",active)):
            signal=model.reconstruct(parts,updates,indices,len(x))
            y,wav=pcm(signal)
            item=engine.inspect(y,wav,name,bits if indices else None,original=x)
            item["rvq_indices"]=indices
            item["clip_fraction"]=float(np.mean(np.abs(signal)>=1))
            tracks.append(item)
            if name=="marked":
                standard=signal
                standard_pcm=y
        notify("reference")
        # Compare the standard path with the released writer. Run both readers
        # on the exact same standard waveform, including its PCM quantization.
        original=engine.net.embed(x,bits)["recon_wm"]
        _,old_wav=pcm(original)
        ref_score,ref_pred=engine.net.decode(standard_pcm)
        aligned=min(len(standard),len(original))
        details["reference"]=dict(author_sha256=sha(old_wav),author_samples=len(original),
            standard_sha256=tracks[2]["sha256"],same_wav=sha(old_wav)==tracks[2]["sha256"],
            compared_samples=aligned,max_abs_delta=float(np.max(np.abs(original[:aligned]-standard[:aligned]))),
            author_score=ref_score,author_prediction=ref_pred,
            same_prediction=ref_pred==tracks[2]["prediction"],score_delta=abs(tracks[2]["score"]-ref_score))
        result["elapsed"]=time.perf_counter()-started
        return result
