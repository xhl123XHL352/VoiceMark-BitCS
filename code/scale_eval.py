"""Bounded-storage inference on complete utterances. Drop WAVs after PCM16 roundtrip; keep deterministic hashes."""
from pathlib import Path
import io,sys,json,argparse,time,statistics,hashlib,os
import numpy as np,soundfile as sf
from vmkit.common import digest,read_jsonl,stable_seed,dump,code_fingerprint,seed_all
from vmkit.metrics import candidates,bit_metrics,quality
from vmkit.model import load_audio,VoiceMark
def read(p):return json.loads(p.read_text(encoding='utf8'))
def pcm(x):
    buf=io.BytesIO()
    sf.write(buf,x,16000,format='WAV',subtype='PCM_16')
    h=hashlib.sha256(buf.getvalue()).hexdigest()
    buf.seek(0)
    return sf.read(buf,dtype='float32')[0],h
def main():
    p=argparse.ArgumentParser()
    p.add_argument('corpus',choices=['libri','vctk'])
    p.add_argument('--root',type=Path,default=Path('scale'))
    p.add_argument('--assets',type=Path,default=Path('assets/voicemark'))
    p.add_argument('--device',choices=['cpu','cuda'],default='cpu')
    p.add_argument('--threads',type=int,default=3)
    p.add_argument('--start',type=int,default=0)
    p.add_argument('--end',type=int)
    p.add_argument('--out',type=Path)
    a=p.parse_args()
    import torch
    seed_all(2025)
    root=a.root
    folder=a.out or root/'direct'/a.corpus
    data=root/'data'
    info=read(data/'manifest.json')[a.corpus]
    manifest=data/(a.corpus+'.jsonl')
    assert digest(manifest)==info['sha256']
    rows=read_jsonl(manifest)
    assert len(rows)==info['samples']
    stop=a.end if a.end is not None else len(rows)
    assert 0<=a.start<stop<=len(rows)
    model=VoiceMark(a.assets,a.device,a.threads)
    cfg=dict(corpus=a.corpus,manifest=info,torch=str(torch.__version__),device=a.device,threads=a.threads,model=model.lock,
             code=digest(__file__),core=code_fingerprint(),seed=2025,policy='One full utterance at a time, 16 kHz PCM16 WAV roundtrip, 100 candidates, 99 unique distractors')
    meta=folder/'protocol.json'
    if meta.exists():assert read(meta)==cfg
    else:dump(meta,cfg)
    path=folder/'records'
    for i in range(a.start,stop):
        r=rows[i];uid=r['id']
        out=path/(uid+'.json')
        if out.exists():
            old=read(out)
            assert old['id']==uid and old['input_sha256']==r['audio_sha256'] and old['index']==i
            continue
        source=data/r['audio']
        assert digest(source)==r['audio_sha256']
        t=time.monotonic()
        original,h0=pcm(load_audio(source))
        bits=r['watermark']
        result=model.embed(original,bits)
        wm,hw=pcm(result['recon_wm'])
        prob,pred=model.decode(wm)
        origprob,origpred=model.decode(original)
        bank=candidates(bits,stable_seed(2025,uid+':bank'))
        row=dict(id=uid,index=i,speaker=r['speaker'],corpus=a.corpus,input_sha256=r['audio_sha256'],original_sha256=h0,wm_sha256=hw,
             watermark=bits,prediction=pred,score=prob,clean_prediction=origpred,clean_score=origprob,
             si_snr=quality(original,wm)['si_snr_db'],seconds=time.monotonic()-t,**bit_metrics(bits,pred,bank))
        dump(out,row)
        if i%10==0 or i<4 or i==stop-1:print(i+1,uid,round(row['seconds'],2),row['bit_acc'],flush=True)
if __name__=='__main__':main()
