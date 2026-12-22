"""Re-create the Figure 3 comparison with identical time, frequency, dB and score axes."""
from pathlib import Path
import argparse,json,base64
import numpy as np
import torch,torchaudio
from vmkit.common import read_jsonl,digest,dump
from vmkit.model import VoiceMark,load_audio
def read(p):return json.loads(p.read_text(encoding='utf8'))
@torch.inference_mode()
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--runs',type=Path,default=Path('runs'))
    ap.add_argument('--assets',type=Path,default=Path('assets/voicemark'))
    args=ap.parse_args()
    b=args.runs/'libri32'
    e=args.runs/'edits8'
    assert read(b/'completion.json')['results_sha256']==digest(b/'results.jsonl')
    assert read(e/'complete.json')['sha256']==digest(e/'measurements.jsonl')
    assert read(e/'settings.json')['source']==read(b/'completion.json')
    rows=read_jsonl(e/'measurements.jsonl')
    uid=read(b/'protocol.json')['manifest'][0]['id']
    x=next(r for r in read_jsonl(b/'results.jsonl') if r['condition']=='original' and r['id']==uid)
    items={'Original':(b/x['audio'],x['audio_sha256'])}
    for m in ['AudioSeal','WavMark','Timbre','VoiceMark']:
        row=next(r for r in rows if r['method']==m and r['condition']=='identity' and r['id']==uid)
        items[m]=(e/row['file'],row['sha256'])
    signals={}
    for k,(path,sha) in items.items():
        assert digest(path)==sha
        signals[k]=torch.from_numpy(load_audio(path))
    length=min(x.numel() for x in signals.values())
    model=VoiceMark(args.assets,'cpu',3)
    mel=torchaudio.transforms.MelSpectrogram(sample_rate=16000,n_fft=512,win_length=400,hop_length=160,n_mels=80)
    panels={}
    maps=[]
    for k,sig in signals.items():
        s=sig[:length].contiguous()
        power=10*torch.log10(mel(s).clamp(min=1e-10))
        maps.append(power)
        score,_,trace=model.model.detect_watermark(model.tensor(s.numpy()))
        trace=trace[0].flatten().cpu().numpy()
        assert abs(float(score)-float(trace.mean()))<1e-4 and np.all((trace>=0)&(trace<=1))
        panels[k]=dict(sha256=items[k][1],score=float(score),trace=trace.tolist(),samples=sig.numel())
        print(k,round(float(score),5),sig.numel(),flush=True)
    top=max(x.max().item() for x in maps)
    for key,data in zip(items,maps):
        bins=((data-top+80)/80*255).clamp(0,255).round().byte().numpy()
        panels[key]['mel']=base64.b64encode(bins.tobytes()).decode()
    dump(args.runs/'figure3.json',dict(id=uid,panels=panels,samples=length,seconds=length/16000,mel_bins=80,
        n_fft=512,win_length=400,hop_length=160,sr=16000,reference_db=top,floor_db=top-80))
if __name__=='__main__':main()
