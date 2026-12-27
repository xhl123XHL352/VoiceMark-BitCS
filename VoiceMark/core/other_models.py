"""Zero-shot adapters. Run synthesis in the respective repository environment, decode in the core env."""
import argparse, sys, os, json, random, time
from pathlib import Path
import numpy as np
import torch, soundfile as sf
from vmkit.common import digest, read_jsonl, write_jsonl, dump, stable_seed,seed_all
from vmkit.metrics import bit_metrics,candidates
from fetch_other import verify,lock

REVS={'cosy':'06becc8476ae40d1cb9afe8143e7311e650a301c','mask':'26f6883110181f1dbfe95c70a7c7dbaf4de5f42a'}
def build(a):
    verify(a.models,a.backend)
    if a.device=='cuda' and not torch.cuda.is_available():raise RuntimeError('No CUDA')
    if a.device=='cpu' and torch.cuda.is_available():raise RuntimeError('Hide GPU for CPU jobs')
    sys.path.insert(0,str(a.repo))
    os.chdir(a.repo)
    if a.backend=='cosy':
        sys.path.insert(0,str(a.matcha or a.repo/'third_party/Matcha-TTS'))
        from cosyvoice.cli.cosyvoice import CosyVoice
        net=CosyVoice(str(a.models),load_jit=False,load_trt=False,fp16=False)
        def infer(prompt,r):
            chunks=list(net.inference_zero_shot(r['target_text'],r['ref_text'],str(prompt),stream=False,text_frontend=False))
            return torch.cat([s['tts_speech'].detach().cpu().flatten() for s in chunks]).numpy(),net.sample_rate
    else:
        import safetensors.torch
        from models.tts.maskgct import maskgct_utils as util
        cfg=util.load_config('./models/tts/maskgct/config/maskgct.json').model
        dev=torch.device(a.device)
        sm,mean,std=util.build_semantic_model(dev)
        sc=util.build_semantic_codec(cfg.semantic_codec,dev)
        enc,dec=util.build_acoustic_codec(cfg.acoustic_codec,dev)
        t2s=util.build_t2s_model(cfg.t2s_model,dev)
        s1=util.build_s2a_model(cfg.s2a_model.s2a_1layer,dev)
        sa=util.build_s2a_model(cfg.s2a_model.s2a_full,dev)
        for module,name in [(sc,'semantic_codec/model'),(enc,'acoustic_codec/model'),(dec,'acoustic_codec/model_1'),(t2s,'t2s_model/model'),
                            (s1,'s2a_model/s2a_model_1layer/model'),(sa,'s2a_model/s2a_model_full/model')]:
            safetensors.torch.load_model(module,str(a.models/(name+'.safetensors')))
        net=util.MaskGCT_Inference_Pipeline(sm,sc,enc,dec,t2s,s1,sa,mean,std,dev)
        def infer(prompt,r):
            wav=net.maskgct_inference(str(prompt),r['ref_text'],r['target_text'],'en','en',target_len=None)
            return np.asarray(wav).flatten(),24000
    return infer

def main():
    p=argparse.ArgumentParser()
    p.add_argument('backend',choices=['cosy','mask'])
    p.add_argument('action',choices=['synthesize','decode'])
    p.add_argument('--repo',type=Path)
    p.add_argument('--matcha',type=Path)
    p.add_argument('--models',type=Path)
    p.add_argument('--assets',type=Path,default=Path('assets/voicemark'))
    p.add_argument('--extra',type=Path,default=Path('assets/extra'))
    p.add_argument('--base',type=Path,default=Path('runs/libri32'))
    p.add_argument('--comparisons',type=Path,default=Path('runs/edits8'))
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--count',type=int,default=8)
    p.add_argument('--methods',nargs='+',default=['Original','VoiceMark'],choices=['Original','VoiceMark','AudioSeal','Timbre','WavMark'])
    p.add_argument('--device',choices=['cpu','cuda'],default='cpu')
    p.add_argument('--threads',type=int,default=4)
    a=p.parse_args()
    torch.set_num_threads(a.threads)
    for key,value in vars(a).items():
        if isinstance(value,Path):setattr(a,key,value.resolve())
    def read(p):return json.loads(p.read_text(encoding='utf8'))
    done=read(a.base/'completion.json')
    assert done['results_sha256']==digest(a.base/'results.jsonl') and done['protocol_sha256']==digest(a.base/'protocol.json')
    protocol=read(a.base/'protocol.json')
    prompts={('Original' if r['condition']=='original' else 'VoiceMark',r['id']):(a.base/r['audio'],r['audio_sha256']) for r in read_jsonl(a.base/'results.jsonl') if r['condition'] in ['original','wm_identity']}
    if set(a.methods)-{'Original','VoiceMark'}:
        assert read(a.comparisons/'complete.json')['sha256']==digest(a.comparisons/'measurements.jsonl')
        assert read(a.comparisons/'settings.json')['source']==done
        prompts.update({(r['method'],r['id']):(a.comparisons/r['file'],r['sha256']) for r in read_jsonl(a.comparisons/'measurements.jsonl') if r['condition']=='identity' and r['method']!='VoiceMark'})
    ids=protocol['manifest'][:a.count]
    assert 0<a.count==len(ids) and len(set(a.methods))==len(a.methods)
    for r in ids:
        assert r['target_text']!=r['ref_text']
        for m in a.methods:
            path,sha=prompts[m,r['id']]
            assert digest(path)==sha
    out=a.out
    out.mkdir(exist_ok=True,parents=True)
    cfg=dict(backend=a.backend,assets=lock[a.backend],source=done,ids=[i['id'] for i in ids],methods=a.methods,code=digest(__file__),repo_target=REVS[a.backend])
    if (out/'protocol.json').exists():assert read(out/'protocol.json')==cfg
    else:dump(out/'protocol.json',cfg)
    dst=out/('clones.jsonl' if a.action=='synthesize' else 'results.jsonl')
    rows=read_jsonl(dst) if dst.exists() else []
    seen=set()
    for r in rows:
        assert digest(out/r['audio'])==r['audio_sha256'] and prompts[r['method'],r['id']][1]==r['prompt_sha256']
        seen.add((r['method'],r['id']))
    if a.action=='synthesize':
        assert a.repo and a.models
        infer=build(a)
    else:
        from vmkit.model import VoiceMark,load_audio
        from compare import load_as,load_tm,load_wav,score,bank_for
        assert read(out/'synthesize.json')['sha256']==digest(out/'clones.jsonl')
        generated={(r['method'],r['id']):r for r in read_jsonl(out/'clones.jsonl')}
        vm=VoiceMark(a.assets,a.device,a.threads)
    for m in a.methods:
        if a.action=='decode':
            if m in ['VoiceMark','Original']:decode=vm.decode
            else:_,decode={'AudioSeal':load_as,'Timbre':load_tm,'WavMark':load_wav}[m](a.extra)
        for info in ids:
            uid=info['id']
            if (m,uid) in seen:continue
            path,sha=prompts[m,uid]
            if a.action=='synthesize':
                seed=stable_seed(protocol['seed'],uid+':tts')
                seed_all(seed)
                start=time.monotonic()
                with torch.no_grad():y,sr=infer(path,info)
                assert np.isfinite(y).all() and np.mean(y*y)>1e-10 and sr*.5<len(y)<sr*60
                target=out/(m+'_'+uid+'.wav')
                sf.write(target,y,sr,subtype='PCM_16')
                r=dict(id=uid,speaker=info['speaker'],method=m,prompt_sha256=sha,ref_text=info['ref_text'],target_text=info['target_text'],tts_seed=seed,
                       audio=target.name,audio_sha256=digest(target),positive=m!='Original',sample_rate=sr,device=a.device,wall_seconds=time.monotonic()-start)
            else:
                r=generated[m,uid]
                assert digest(out/r['audio'])==r['audio_sha256'] and sha==r['prompt_sha256']
                with torch.inference_mode():prob,pred=decode(load_audio(out/r['audio'],60))
                r.update(prediction=pred,score=prob)
                if m!='Original':
                    bits=info['watermark'][:10 if m=='Timbre' else 16]
                    r.update(watermark=bits,**score(bits,pred,bank_for(bits,a.base,uid,protocol['seed'])))
            rows.append(r)
            write_jsonl(dst.with_suffix('.tmp'),rows)
            dst.with_suffix('.tmp').replace(dst)
            print(a.backend,m,uid,r.get('bit_acc'),flush=True)
    assert len(rows)==a.count*len(a.methods)
    dump(out/(a.action+'.json'),dict(rows=len(rows),sha256=digest(dst)))
if __name__=='__main__':main()
