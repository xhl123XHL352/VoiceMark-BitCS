"""Independent check using the unmodified upstream decode_for_ui entry point and 22.05 kHz roundtrip."""
import argparse,sys,os,json,tempfile
from pathlib import Path
import torch,torchaudio,soundfile as sf
from vmkit.assets import verify_group
from vmkit.model import working_directory
from vmkit.common import read_jsonl,digest,dump,stable_seed

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--runs',type=Path,default=Path('runs'))
    ap.add_argument('--assets',type=Path,default=Path('assets/voicemark'))
    a=ap.parse_args()
    torch.set_num_threads(4)
    assets=a.assets.resolve()
    verify_group(assets)
    sys.path.insert(0,str(assets))
    with working_directory(assets):
        from infer import WatermarkSolver
        solver=WatermarkSolver()
        solver.load_model('.','voicemark.pth')
    base=a.runs/'libri32'
    prompts={(r['id'],r['condition']):r for r in read_jsonl(base/'results.jsonl')}
    meta=json.loads((base/'protocol.json').read_text(encoding='utf8'))
    first={r['id']:r for r in meta['manifest'][:8]}
    out={}
    for name,sr in [('f5_8',24000),('cosy8',22050),('mask8',24000)]:
        root=a.runs/name
        if not (root/'results.jsonl').is_file():continue
        checks=[]
        for r in read_jsonl(root/'results.jsonl'):
            uid=r['id']
            prompt=prompts[uid,'wm_identity' if r['positive'] else 'original']
            assert digest(base/prompt['audio'])==prompt['audio_sha256']==r['prompt_sha256']
            assert first[uid]['target_text']==r['target_text']!=r['ref_text']==first[uid]['ref_text']
            assert stable_seed(meta['seed'],uid+':tts')==r['tts_seed']
            if r['positive']:assert r['watermark']==prompt['watermark']
            p=root/r['audio']
            assert digest(p)==r['audio_sha256'] and sf.info(p).samplerate==sr and sf.info(p).channels==1
            prob,bits=solver.decode_for_ui(str(p))
            assert bits==r['prediction'] and abs(prob-r.get('score',r.get('presence_score')))<1e-4
            checks.append(dict(id=uid,positive=r['positive'],sha256=digest(p),score=float(prob),prediction=bits,seconds=sf.info(p).duration))
        assert len(checks)==16
        out[name]=checks
        print(name,len(checks),'verified',flush=True)
    results=[]
    with tempfile.TemporaryDirectory() as tmp:
        for uid in first:
            r=prompts[uid,'wm_identity']
            x,rate=torchaudio.load(str(base/r['audio']))
            y=torchaudio.transforms.Resample(rate,22050)(x)
            path=Path(tmp)/'sample.wav'
            sf.write(path,y[0].numpy(),22050,subtype='PCM_16')
            prob,pred=solver.decode_for_ui(str(path))
            results.append(dict(id=uid,watermark=r['watermark'],prediction=pred,score=float(prob),correct=16-(int(r['watermark'],2)^int(pred,2)).bit_count()))
    out['resample22050']=results
    print('22.05 kHz control',sum(x['correct'] for x in results),'/128',flush=True)
    dump(a.runs/'official_check.json',out)
if __name__=='__main__':main()
