"""Export checked, frame-level model outputs and 80-band log Mel panels (CPU)."""
import argparse, json, base64
from pathlib import Path
import numpy as np
import torch, torchaudio
from vmkit.common import dump, read_jsonl, digest, stable_seed
from vmkit.metrics import bit_metrics, candidates
from vmkit.model import VoiceMark, load_audio

@torch.inference_mode()
def main():
    p=argparse.ArgumentParser()
    p.add_argument('prompts',type=Path)
    p.add_argument('clones',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--assets',type=Path,default=Path('assets/voicemark'))
    p.add_argument('--threads',type=int,default=3)
    p.add_argument('--other',action='store_true')
    a=p.parse_args()
    meta=json.loads((a.prompts/'protocol.json').read_text(encoding='utf8'))
    done=json.loads((a.prompts/'completion.json').read_text())
    cp=json.loads((a.clones/'protocol.json').read_text())
    assert (cp['source']['protocol_sha256'] if a.other else cp['embed_protocol_sha256'])==digest(a.prompts/'protocol.json')==done['protocol_sha256']
    assert digest(a.prompts/'results.jsonl')==done['results_sha256']
    base={(r['id'],r['condition']):r for r in read_jsonl(a.prompts/'results.jsonl')}
    if a.other:
        assert json.loads((a.clones/'decode.json').read_text())['sha256']==digest(a.clones/'results.jsonl')
        synth={}
        cp['ids']=[]
        for r in read_jsonl(a.clones/'results.jsonl'):
            if r['method'] not in ('Original','VoiceMark'):continue
            key='f5_wm_prompt' if r['positive'] else 'f5_clean_prompt'
            synth[r['id'],key]=dict(r,condition=key,presence_score=r['score'])
            if r['id'] not in cp['ids']:cp['ids'].append(r['id'])
    else:
        synth={(r['id'],r['condition']):r for r in read_jsonl(a.clones/'clones.jsonl')}
    vm=VoiceMark(a.assets,'cpu',a.threads)
    mel=torchaudio.transforms.MelSpectrogram(sample_rate=16000,n_fft=512,win_length=400,hop_length=160,n_mels=80)
    saved=json.loads(a.out.read_text(encoding='utf8')) if a.out.exists() else {}
    for uid in cp['ids']:
        if (uid,'f5_wm_prompt') not in synth: continue
        part={}
        for root,record in [(a.prompts,base[uid,'original']),(a.prompts,base[uid,'wm_identity']),
                            (a.clones,synth[uid,'f5_clean_prompt']),(a.clones,synth[uid,'f5_wm_prompt'])]:
            if a.other and root==a.prompts:continue
            wav=root/record['audio']
            sha=digest(wav)
            assert sha==record['audio_sha256']
            key=record['method'] if a.other else record['condition']
            if root==a.clones:
                prompt=base[uid,'wm_identity' if record['positive'] else 'original']
                assert prompt['audio_sha256']==record['prompt_sha256']
                assert record['ref_text']!=record['target_text']
            prev=saved.get(uid,{}).get(key)
            if prev and prev['sha256']==sha:
                part[key]=prev
                continue
            x=load_audio(wav,60)
            prob,b,trace=vm.model.detect_watermark(vm.tensor(x))
            pred=''.join(map(str,b[0].int().tolist()))
            if 'prediction' in record:
                assert pred==record['prediction'] and abs(prob-record['presence_score'])<.0001
            s=10*torch.log10(mel(torch.from_numpy(x)).clamp(min=1e-10))
            s=((s-s.max()+80)/80*255).clamp(0,255).round().byte().numpy()
            res=dict(sha256=sha,score=float(prob),pred=pred,frames=np.round(trace[0].numpy().astype(float),5).tolist(),
                     mel=base64.b64encode(s.tobytes()).decode(),seconds=len(x)/16000,
                     peaks=[round(float(np.max(np.abs(v))),5) for v in np.array_split(x,360)])
            if record['positive']:
                bank=json.loads((a.prompts/'candidates'/(uid+'.json')).read_text())
                assert bank==candidates(record['watermark'],stable_seed(meta['seed'],uid+':bank'))
                res.update(bit_metrics(record['watermark'],pred,bank))
            part[key]=res
            print(uid,key,pred,round(prob,5),res.get('bit_acc'),res.get('far_expected'),flush=True)
        saved[uid]=part
        tmp=a.out.with_suffix('.tmp')
        dump(tmp,saved)
        tmp.replace(a.out)

if __name__=='__main__': main()
