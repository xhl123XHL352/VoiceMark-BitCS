"""Compute Table 3 objective metrics from paired, saved 16 kHz WAVs."""
import json, argparse, sys, wave, hashlib
from pathlib import Path
import numpy as np
from vmkit.metrics import quality
from vmkit.common import dump, read_jsonl, digest

def read(p):
    with wave.open(str(p),'rb') as w:
        assert (w.getnchannels(),w.getframerate(),w.getsampwidth())==(1,16000,2)
        return np.frombuffer(w.readframes(w.getnframes()),'<i2').astype('float64')/32768

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('prompts',type=Path)
    ap.add_argument('out',type=Path)
    ap.add_argument('--extra',type=Path)
    a=ap.parse_args()
    run=a.prompts
    assert json.loads((run/'completion.json').read_text())['results_sha256']==digest(run/'results.jsonl')
    rows=read_jsonl(run/'results.jsonl')
    pairs={}
    for r in rows:
        if r['condition'] not in ('original','wm_identity','codec_reconstruction'):continue
        assert digest(run/r['audio'])==r['audio_sha256']
        pairs.setdefault(r['id'],{})[r['condition']]=run/r['audio']
    if a.extra:
        for r in read_jsonl(a.extra/'measurements.jsonl'):
            if r['condition']=='identity' and r['method']=='AudioSeal' or r['condition']=='encodec' and r['method']=='Original':
                assert digest(a.extra/r['file'])==r['sha256']
                pairs[r['id']]['EnCodec' if r['method']=='Original' else 'AudioSeal']=a.extra/r['file']
    results=[]
    for key,v in pairs.items():
        x=read(v['original'])
        for name,file in v.items():
            if name=='original':continue
            res=quality(x,read(file),perceptual=True)
            results.append(dict(id=key,method={'wm_identity':'VoiceMark','codec_reconstruction':'SpeechTokenizer'}.get(name,name),
                                original_sha256=digest(v['original']),output_sha256=digest(file),**res))
    means={}
    for method in sorted(set(x['method'] for x in results)):
        group=[r for r in results if r['method']==method]
        means[method]=dict(n=len(group),**{m:float(np.mean([x[m] for x in group])) for m in ('pesq','si_snr_db','stoi')})
    print(means)
    dump(a.out,dict(means=means,rows=results,settings='PESQ WB, STOI non-extended, zero-mean SI-SNR, shared prefix, 16 kHz, PCM16'))
if __name__=='__main__':main()
