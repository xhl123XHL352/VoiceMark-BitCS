"""Use the same staged MaskGCT inference on the three baseline prompts."""
import argparse,sys,os
from pathlib import Path
from vmkit.common import digest,stable_seed,read_jsonl,write_jsonl,dump
import mask_staged as core
import torch
read=core.read
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('stage',choices=['features','codes','semantic','first','full','wave','decode'])
    for k,v in dict(base='runs/libri32',comparisons='runs/edits8',out='runs/mask_controls',repo='external/Amphion',
                    models='assets/mask',w2v='assets/w2v',extra='assets/extra').items():
        ap.add_argument('--'+k,type=Path,default=Path(v))
    ap.add_argument('--device',default='cpu',choices=['cpu','cuda'])
    ap.add_argument('--threads',type=int,default=5)
    a=ap.parse_args()
    for k,v in vars(a).items():
        if isinstance(v,Path):setattr(a,k,v.resolve())
    torch.set_num_threads(a.threads)
    source=read(a.base/'completion.json')
    assert source['protocol_sha256']==digest(a.base/'protocol.json') and source['results_sha256']==digest(a.base/'results.jsonl')
    protocol=read(a.base/'protocol.json')
    meta=read(a.comparisons/'complete.json')
    assert meta['sha256']==digest(a.comparisons/'measurements.jsonl') and read(a.comparisons/'settings.json')['source']==source
    prompts={(x['method'],x['id']):x for x in read_jsonl(a.comparisons/'measurements.jsonl') if x['condition']=='identity'}
    rows=[]
    for m in ['AudioSeal','Timbre','WavMark']:
        for item in protocol['manifest'][:8]:
            uid=item['id']
            src=prompts[m,uid]
            assert digest(a.comparisons/src['file'])==src['sha256']
            key=m+'_'+uid
            rows.append(dict(key=key,id=uid,method=m,speaker=item['speaker'],prompt=src['file'],prompt_sha256=src['sha256'],
                ref_text=item['ref_text'],target_text=item['target_text'],tts_seed=stable_seed(protocol['seed'],uid+':tts'),
                watermark=item['watermark'][:10 if m=='Timbre' else 16],audio=key+'.wav',positive=True,sample_rate=24000))
    assert len(rows)==24
    out=a.out
    cfg=dict(source=source,comparisons=meta,repo=core.REV,code=digest(__file__),inference=digest(core.__file__),
             rows=rows,models=core.lock['mask'],frontend=core.lock['w2v'],device=a.device,steps=[25,[25,10]+[1]*10],cfg=2.5,rescale=.75)
    if a.stage=='decode':
        from vmkit.model import load_audio
        from compare import load_tm,load_as,load_wav,score,bank_for
        cfg['device']=read(out/'protocol.json')['device']
        assert cfg==read(out/'protocol.json') and read(out/'synthesize.json')['sha256']==digest(out/'clones.jsonl')
        rr=read_jsonl(out/'clones.jsonl')
        assert len(rr)==len(rows)
        for old,r in zip(rows,rr):
            assert all(r[k]==v for k,v in old.items()) and digest(out/r['audio'])==r['audio_sha256']
        for m,model in [('AudioSeal',load_as),('Timbre',load_tm),('WavMark',load_wav)]:
            _,decode=model(a.extra)
            for r in rr:
                if r['method']!=m:continue
                with torch.inference_mode():prob,pred=decode(load_audio(out/r['audio'],60))
                bits=r['watermark']
                r.update(score=prob,prediction=pred,**score(bits,pred,bank_for(bits,a.base,r['id'],protocol['seed'])))
            del decode
        write_jsonl(out/'results.jsonl',rr)
        dump(out/'decode.json',dict(rows=len(rr),sha256=digest(out/'results.jsonl')))
        return
    (out/'cache').mkdir(parents=True,exist_ok=True)
    if (out/'protocol.json').exists():assert cfg==read(out/'protocol.json')
    else:dump(out/'protocol.json',cfg)
    keys={'codes':['acoustic_codec','semantic_codec'],'semantic':['t2s_model'],'first':['1layer'],'full':['s2a_model_full'],'wave':['acoustic_codec']}
    from fetch_other import valid
    for f in core.lock['mask']['files']:
        name=f['rfilename']
        if any(k in name for k in keys.get(a.stage,[])):assert valid(a.models/name,f),name
    core.device=torch.device(a.device)
    a.base=a.comparisons
    core.args=a
    os.chdir(a.repo)
    sys.path.insert(0,str(a.repo))
    core.execute(a.stage,rows)
if __name__=='__main__':main()
