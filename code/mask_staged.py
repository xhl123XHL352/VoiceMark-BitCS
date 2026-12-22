"""Memory-limited English MaskGCT inference, preserving the upstream steps and target-length rule."""
import argparse,os,sys,io,json,importlib.util,random,gc
from pathlib import Path
import torch, numpy as np, soundfile as sf
from vmkit.common import dump,digest,read_jsonl,write_jsonl,seed_all,stable_seed
from fetch_other import lock,verify
REV='26f6883110181f1dbfe95c70a7c7dbaf4de5f42a'
def file_module(path):
    spec=importlib.util.spec_from_file_location(path.stem,path)
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    return mod
def phones():
    # Import only the pinned English normalizer and tokenizer. Bypass other-language dependencies.
    import espeakng_loader
    from phonemizer.backend.espeak.wrapper import EspeakWrapper
    os.environ['ESPEAK_DATA_PATH']=espeakng_loader.get_data_path()
    EspeakWrapper.set_library(espeakng_loader.get_library_path())
    root=Path('models/tts/maskgct/g2p/g2p')
    normal=file_module(root/'english.py')
    tok=file_module(root/'text_tokenizers.py').TextTokenizer(language='en-us')
    vocab=json.loads((root/'vocab.json').read_text(encoding='utf8'))['vocab']
    def encode(s):
        assert s.isascii() and any(c.isalpha() for c in s)
        ph=normal.english_to_ipa(s,tok)
        ids=[vocab[t] for t in ph.split('\t')[0].split('|') if t in vocab]
        if ph.endswith('_'):ids.pop()
        assert ids
        return ids
    return encode

def read(p):return json.loads(p.read_text(encoding='utf8'))
def save(p,obj):
    tmp=p.with_suffix('.tmp')
    torch.save(obj,tmp);tmp.replace(p)
def restore(p):return torch.load(p,map_location='cpu',weights_only=True)
def weights(module,name):
    from safetensors.torch import load_file
    module.load_state_dict(load_file(str(args.models/(name+'.safetensors')),device='cpu'),strict=True)
    return module.eval().to(device)
def context():
    from utils.util import load_config
    from models.codec.amphion_codec.codec import CodecEncoder,CodecDecoder
    from models.codec.kmeans.repcodec_model import RepCodec
    from models.tts.maskgct.maskgct_s2a import MaskGCT_S2A
    from models.tts.maskgct.maskgct_t2s import MaskGCT_T2S
    cfg=load_config('models/tts/maskgct/config/maskgct.json').model
    return cfg,CodecEncoder,CodecDecoder,RepCodec,MaskGCT_T2S,MaskGCT_S2A

@torch.no_grad()
def execute(stage,rows):
    cfg,Enc,Dec,Rep,T2,S2=context()
    if stage=='features':
        import librosa
        from transformers import Wav2Vec2BertModel,SeamlessM4TFeatureExtractor
        verify(args.w2v,'w2v')
        enc=phones()
        model=Wav2Vec2BertModel.from_pretrained(str(args.w2v),low_cpu_mem_usage=True,local_files_only=True).eval().to(device)
        proc=SeamlessM4TFeatureExtractor.from_pretrained(str(args.w2v),local_files_only=True)
        stats=restore('models/tts/maskgct/ckpt/wav2vec2bert_stats.pt')
    elif stage=='codes':
        import librosa
        sm=weights(Rep(cfg=cfg.semantic_codec),'semantic_codec/model')
        ac=weights(Enc(cfg=cfg.acoustic_codec.encoder),'acoustic_codec/model')
        decoder=weights(Dec(cfg=cfg.acoustic_codec.decoder),'acoustic_codec/model_1')
    elif stage=='semantic':
        model=weights(T2(cfg=cfg.t2s_model),'t2s_model/model')
    elif stage=='first':
        model=weights(S2(cfg=cfg.s2a_model.s2a_1layer),'s2a_model/s2a_model_1layer/model')
    elif stage=='full':
        model=weights(S2(cfg=cfg.s2a_model.s2a_full),'s2a_model/s2a_model_full/model')
    elif stage=='wave':
        decoder=weights(Dec(cfg=cfg.acoustic_codec.decoder),'acoustic_codec/model_1')
    log=args.out/(stage+'.json')
    checked=read(log) if log.exists() else {}
    def cache(r,s):return args.out/'cache'/(r['key']+'_'+s+'.pt')
    for r in rows:
        uid=r['key']
        wav=args.out/r['audio']
        target=wav if stage=='wave' else cache(r,stage)
        if uid in checked:
            if digest(target)!=checked[uid]:raise ValueError('Corrupt output '+uid)
            continue
        print(stage,uid,flush=True)
        source=args.base/r['prompt']
        seed_all(r['tts_seed'])
        if stage=='features':
            x=librosa.load(str(source),sr=16000)[0]
            p,t=enc(r['ref_text']),enc(r['target_text'])
            inp=proc(x,sampling_rate=16000,return_tensors='pt')
            h=model(input_features=inp.input_features.to(device),attention_mask=inp.attention_mask.to(device),output_hidden_states=True).hidden_states[17].cpu()
            save(target,dict(h=(h-stats['mean'])/torch.sqrt(stats['var']),length=int(len(x)*len(t)/len(p)/16000*50),phones=torch.LongTensor([p+t])))
        elif stage=='codes':
            f=restore(cache(r,'features'))
            sem,_=sm.quantize(f['h'].to(device))
            x=librosa.load(str(source),sr=24000)[0]
            latent=ac(torch.from_numpy(x)[None,None].to(device))
            _,vq,_,_,_=decoder.quantizer(latent)
            save(target,dict(sem=sem.cpu(),ac=vq.permute(1,2,0).cpu()))
        elif stage=='semantic':
            f=restore(cache(r,'features'))
            sem=restore(cache(r,'codes'))['sem'].to(device)
            pred=model.reverse_diffusion(sem,f['length'],f['phones'].to(device),n_timesteps=25,cfg=2.5,rescale_cfg=.75)
            save(target,torch.cat([sem,pred],dim=-1).cpu())
        elif stage in ['first','full']:
            sem=restore(cache(r,'semantic')).to(device)
            acode=restore(cache(r,'codes'))['ac'].to(device)
            cond=model.cond_emb(sem)
            kw=dict(temp=1.5,filter_thres=.98,n_timesteps=[25],cfg=2.5,rescale_cfg=.75)
            if stage=='full':kw.update(n_timesteps=[25,10]+[1]*10,gt_code=restore(cache(r,'first')).to(device))
            pred=model.reverse_diffusion(cond,acode,**kw)
            save(target,pred.cpu())
        else:
            pred=restore(cache(r,'full')).to(device)
            y=decoder(decoder.vq2emb(pred.permute(2,0,1),n_quantizers=12))[0][0].cpu().numpy()
            assert np.isfinite(y).all() and np.mean(y*y)>1e-10 and 12000<len(y)<1440000
            sf.write(wav,y,24000,subtype='PCM_16')
        checked[uid]=digest(target)
        dump(log,checked)
    if stage=='wave':
        for r in rows:r['audio_sha256']=checked[r['key']]
        write_jsonl(args.out/'clones.jsonl',rows)
        dump(args.out/'synthesize.json',dict(rows=len(rows),sha256=digest(args.out/'clones.jsonl')))

def main():
    global args,device
    p=argparse.ArgumentParser()
    p.add_argument('stage',choices=['check','features','codes','semantic','first','full','wave','decode'])
    p.add_argument('--repo',type=Path,default=Path('external/Amphion'))
    p.add_argument('--base',type=Path,default=Path('runs/libri32'))
    p.add_argument('--models',type=Path,default=Path('assets/mask'))
    p.add_argument('--w2v',type=Path,default=Path('assets/w2v'))
    p.add_argument('--assets',type=Path,default=Path('assets/voicemark'))
    p.add_argument('--out',type=Path,default=Path('runs/mask8'))
    p.add_argument('--count',type=int,default=8)
    p.add_argument('--threads',type=int,default=5)
    p.add_argument('--device',default='cpu',choices=['cpu','cuda'])
    args=p.parse_args()
    for k,v in vars(args).items():
        if isinstance(v,Path):setattr(args,k,v.resolve())
    device=torch.device(args.device);torch.set_num_threads(args.threads)
    out=args.out
    done=read(args.base/'completion.json')
    assert done['protocol_sha256']==digest(args.base/'protocol.json') and done['results_sha256']==digest(args.base/'results.jsonl')
    protocol=read(args.base/'protocol.json')
    items=protocol['manifest'][:args.count]
    assert len(items)==args.count>0
    prompts={(r['id'],r['condition']):r for r in read_jsonl(args.base/'results.jsonl')}
    rows=[]
    for item in items:
        uid=item['id']
        for m,k in [('Original','original'),('VoiceMark','wm_identity')]:
            src=prompts[uid,k]
            assert digest(args.base/src['audio'])==src['audio_sha256']
            key=m+'_'+uid
            rows.append(dict(key=key,id=uid,method=m,speaker=item['speaker'],prompt=src['audio'],prompt_sha256=src['audio_sha256'],
              ref_text=item['ref_text'],target_text=item['target_text'],tts_seed=stable_seed(protocol['seed'],uid+':tts'),watermark=item['watermark'],
              audio=key+'.wav',positive=m=='VoiceMark',sample_rate=24000))
    if args.stage=='decode':
        from vmkit.model import VoiceMark,load_audio
        from vmkit.metrics import bit_metrics
        assert read(out/'synthesize.json')['sha256']==digest(out/'clones.jsonl')
        assert read(out/'protocol.json')['source']==done
        vm=VoiceMark(args.assets,'cpu',args.threads)
        rr=read_jsonl(out/'clones.jsonl')
        assert len(rr)==len(rows)
        for old,r in zip(rows,rr):
            assert all(r[k]==v for k,v in old.items()) and digest(out/r['audio'])==r['audio_sha256']
            prob,pred=vm.decode(load_audio(out/r['audio'],60))
            r.update(score=prob,prediction=pred)
            if r['positive']:r.update(bit_metrics(r['watermark'],pred,read(args.base/'candidates'/(r['id']+'.json'))))
        write_jsonl(out/'results.jsonl',rr)
        dump(out/'decode.json',dict(rows=len(rr),sha256=digest(out/'results.jsonl')))
        return
    os.chdir(args.repo)
    sys.path.insert(0,str(args.repo))
    if args.stage=='check':
        context()
        tok=phones()
        print('prompt and target phone counts',[(len(tok(r['ref_text'])),len(tok(r['target_text']))) for r in rows[::2]])
        return
    (out/'cache').mkdir(parents=True,exist_ok=True)
    cfg=dict(source=done,code=digest(Path(__file__).resolve()),repo=REV,models=lock['mask'],frontend=lock['w2v'],device=args.device,rows=rows,
        rng='reset to same paired seed at each staged forward',steps=[25,[25,10]+[1]*10],cfg=2.5,rescale=.75)
    if (out/'protocol.json').exists():assert read(out/'protocol.json')==cfg
    else:dump(out/'protocol.json',cfg)
    if args.stage!='features':
        for f in lock['mask']['files']:
            name=f['rfilename']
            if ((args.stage in ['wave','codes'] and name.startswith('acoustic_codec')) or (args.stage=='codes' and name.startswith('semantic_codec'))
                or (args.stage=='semantic' and name.startswith('t2s_model')) or (args.stage=='first' and '1layer' in name) or (args.stage=='full' and 'full' in name)):
                from fetch_other import valid
                assert valid(args.models/name,f),name
    execute(args.stage,rows)
if __name__=='__main__':main()
