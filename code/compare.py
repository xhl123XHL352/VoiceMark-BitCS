"""Paper-guided comparisons. Inputs, predicted bits and misses survive interruptions."""
import argparse, json, hashlib, functools, urllib.request, tempfile, subprocess
from pathlib import Path
import numpy as np
import torch, torchaudio, soundfile as sf, julius
from vmkit.common import digest, dump, read_jsonl, write_jsonl, stable_seed
from vmkit.model import VoiceMark, load_audio, save_audio
from vmkit.metrics import bit_metrics
VM='VoiceMark'
AS='AudioSeal'
WAV='WavMark'
TM='Timbre'
F='step59000_snr39.99_pesq4.35_BERP_none0.30_mean1.81_std1.81.model.pkl'
T='compressed_none-conv2_ep_20_2023-01-17_23_01_01.pth.tar'
TREPO='https://raw.githubusercontent.com/TimbreWatermarking/TimbreWatermarking/c41e7d75637f162d462ef2159acc5149b6c8071a/watermarking_model/'
AREPO='https://huggingface.co/facebook/audioseal/resolve/3c19eba53390776cf2cc9ed5f6c9ac67ce72ecba/'
EREPO='https://dl.fbaipublicfiles.com/encodec/v0/'
E='encodec_24khz-d7cc33bc.th'
FILES={
 E:(EREPO+E,'d7cc33bcf1aad7f2dad9836f36431530744abeace3ca033005e3290ed4fa47bf'),
 F:('https://huggingface.co/M4869/WavMark/resolve/0ad3c7b74f641bddb61f6b85cdf2de0d93a5bfef/'+F,'7a3d873d115c2c644685fb4cf109bdb299718296b88c871d3cf1c8e4cbc13144'),
 'generator_base.pth':(AREPO+'generator_base.pth','7a845b5fbe9364a63a3909d8ab3fe064d13a76ae4c2e983573e08c69b7b51748'),
 'detector_base.pth':(AREPO+'detector_base.pth','8a78e8a83584113523e161fc599fcab10fd0e94c04d2eb9d2fa1e9ec91ab69d9'),
 'watermarking_model/model/blocks.py':(TREPO+'model/blocks.py','2a30d2d17fcb36344720d03b3082c277eaed04b1c396374a630365ba12d6fd69'),
 'watermarking_model/results/ckpt/pth/'+T:(TREPO+'results/ckpt/pth/'+T,'5a52dad52607ca7e00c6498c142fbeb3d450acb3dbcbe5fba08962fd2114eaf4')}
def fetch(folder,name):
    url,expected=FILES[name]
    dest=folder/name
    if not dest.exists():
        dest.parent.mkdir(parents=True,exist_ok=True)
        tmp=dest.with_suffix('.part')
        urllib.request.urlretrieve(url,tmp)
        if digest(tmp)!=expected:raise ValueError('invalid download '+name)
        tmp.replace(dest)
    if digest(dest)!=expected:raise ValueError('checksum mismatch '+name)
    return dest

def tensor(x):
    return torch.from_numpy(np.ascontiguousarray(x)).float().view(1,1,-1)
def array(t):
    return t.detach().cpu().flatten().numpy()
def bitstring(t):
    return ''.join(str(int(x)) for x in t.flatten().tolist())

def load_as(folder):
    from audioseal import AudioSeal
    from audioseal.loader import load_local_model_config
    import yaml
    from omegaconf import OmegaConf
    nets=[]
    for name,ckpt,func in [('audioseal_wm_16bits','generator_base.pth',AudioSeal.load_generator),
                           ('audioseal_detector_16bits','detector_base.pth',AudioSeal.load_detector)]:
        card=load_local_model_config(name)
        card.checkpoint=str(fetch(folder,ckpt).resolve())
        with tempfile.TemporaryDirectory() as tmp:
            stem=Path(tmp).resolve()/name
            OmegaConf.save(card,str(stem)+'.yaml')
            nets.append(func(str(stem)).eval())
    gen,det=nets
    def encode(x,b):
        t=tensor(x)
        return array(t+gen.get_watermark(t,16000,message=torch.tensor([list(map(int,b))])))
    def decode(x):
        prob,b=det.detect_watermark(tensor(x),16000)
        return float(prob),bitstring(b)
    return encode,decode

def load_wav(folder):
    import wavmark
    w=wavmark.load_model(str(fetch(folder,F))).eval()
    def encode(x,b):return wavmark.encode_watermark(w,x,np.array(list(map(int,b))))[0]
    def decode(x):
        msg,extra=wavmark.decode_watermark(w,x)
        return None,bitstring(msg) if msg is not None else None
    return encode,decode

def load_tm(folder):
    # Independent implementation of the published test_forward path using the checkpoint's fixed STFT bases.
    import importlib.util
    B=fetch(folder,'watermarking_model/model/blocks.py')
    spec=importlib.util.spec_from_file_location('timbre_blocks',B)
    b=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(b)
    ck=torch.load(fetch(folder,'watermarking_model/results/ckpt/pth/'+T),map_location='cpu',weights_only=False)
    en,de=ck['encoder'],ck['decoder']
    def part(module,sd,key):
        prefix=key+'.'
        module.load_state_dict({k[len(prefix):]:v for k,v in sd.items() if k.startswith(prefix)},strict=True)
        return module.eval()
    msg_in=part(b.FCBlock(10,513,activation=torch.nn.LeakyReLU(inplace=True)),en,'msg_linear_in')
    msg_out=part(b.FCBlock(513,10),de,'msg_linear_out')
    enc=part(b.Conv2Encoder(input_channel=1,hidden_dim=64,block='skip',n_layers=3),en,'ENc')
    emb=part(b.WatermarkEmbedder(input_channel=66,hidden_dim=64,block='skip',n_layers=4),en,'EM')
    ext=part(b.WatermarkExtracter(input_channel=1,hidden_dim=64,block='skip'),de,'EX')
    def stft(t,sd):
        z=torch.nn.functional.conv1d(torch.nn.functional.pad(t,(512,512),mode='reflect'),sd['stft.forward_basis'],stride=256)
        r,i=z.chunk(2,1)
        return (r.square()+i.square()).sqrt(),torch.atan2(i,r)
    def encode(x,bits):
        x22=torchaudio.functional.resample(tensor(x),16000,22050)
        m,p=stft(x22,en)
        msg=torch.tensor([[list(map(int,bits))]],dtype=torch.float32)*2-1
        feature=msg_in(msg).transpose(1,2).unsqueeze(1).expand(-1,-1,-1,m.shape[-1])
        marked=emb(torch.cat([enc(m[:,None]),m[:,None],feature],1)).squeeze(1)
        z=torch.cat([marked*torch.cos(p),marked*torch.sin(p)],1)
        y=torch.nn.functional.conv_transpose1d(z,en['stft.inverse_basis'],stride=256)
        weight=torch.nn.functional.conv_transpose1d(torch.ones(1,1,z.shape[-1]),torch.hann_window(1024).square().view(1,1,-1),stride=256)
        y=(y*4/weight.clamp(min=1e-20))[:,:,512:512+x22.shape[-1]]
        return array(torchaudio.functional.resample(y,22050,16000))[:len(x)]
    def decode(x):
        m,_=stft(torchaudio.functional.resample(tensor(x),16000,22050),de)
        f=ext(m[:,None]).squeeze(1).mean(2,keepdim=True).transpose(1,2)
        return None,bitstring(msg_out(f).gt(0))
    return encode,decode

def load_codec(folder):
    from encodec import EncodecModel
    fetch(folder,E)
    model=EncodecModel.encodec_model_24khz(pretrained=False)
    model.load_state_dict(torch.load(folder/E,weights_only=True,map_location='cpu'))
    model.set_target_bandwidth(6.0)
    model.eval()
    def codec(x):
        y=julius.resample_frac(tensor(x),16000,24000)
        return array(julius.resample_frac(model.decode(model.encode(y)),24000,16000))[:len(x)]
    return codec

def edit(x,cond,seed,codec):
    y=tensor(x)
    if cond=='identity':return x
    if cond=='encodec':return codec(x)
    if cond=='resample':return array(julius.resample_frac(julius.resample_frac(y,16000,32000),32000,16000))
    if cond=='boost':return x*1.2
    if cond=='duck':return x*.8
    if cond=='low':return array(julius.lowpass_filter(y,5000/16000))
    if cond=='high':return array(julius.highpass_filter(y,500/16000))
    if cond=='band':return array(julius.bandpass_filter(y,300/16000,8000/16000))
    if cond=='white':return array(y+torch.randn(y.shape,generator=torch.Generator().manual_seed(seed))*.001)
    if cond=='mp3':
        with tempfile.TemporaryDirectory() as tmp:
            src,mp,dst=[Path(tmp)/s for s in ('a.wav','b.mp3','c.wav')]
            save_audio(src,x)
            for cmd in ([str(src),'-c:a','libmp3lame','-b:a','128k',str(mp)],[str(mp),'-ar','16000',str(dst)]):
                subprocess.run(['ffmpeg','-loglevel','error','-i',*cmd],check=True)
            return load_audio(dst)
    raise ValueError(cond)

def bank_for(bits,base,uid,seed):
    if len(bits)==16:
        bank=json.loads((base/'candidates'/(uid+'.json')).read_text())
        assert bank[0]==bits and len(set(bank))==100
        return bank
    import random
    n=len(bits)
    return [bits]+[format(i,'0%db'%n) for i in random.Random(stable_seed(seed,uid+':tm')).sample([i for i in range(2**n) if i!=int(bits,2)],99)]

def score(truth,pred,bank):
    if pred is None:return {'status':'no_payload','bit_acc':None,'message_exact':0,'far_expected':None}
    assert len(pred)==len(truth)
    # Append the same constant suffix to every vector to reuse the fixed 16-bit Hamming implementation.
    z='0'*(16-len(truth))
    values=bit_metrics(truth+z,pred+z,[b+z for b in bank])
    values['bit_acc']=1-values['bit_errors']/len(truth)
    return dict(status='decoded',**values)

@torch.inference_mode()
def main():
    p=argparse.ArgumentParser()
    p.add_argument('--prompts',type=Path,required=True)
    p.add_argument('--assets',type=Path,default=Path('assets/voicemark'))
    p.add_argument('--extra',type=Path,default=Path('assets/extra'))
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--count',type=int,default=8)
    p.add_argument('--threads',type=int,default=3)
    p.add_argument('--methods',nargs='+',choices=['Original',AS,TM,WAV,VM],default=['Original',AS,VM,TM,WAV])
    p.add_argument('--conditions',nargs='+',choices=['identity','resample','boost','duck','low','high','band','white','mp3','encodec'],
                   default=['identity','resample','boost','duck','low','high','band','white','mp3','encodec'])
    a=p.parse_args()
    torch.set_num_threads(a.threads)
    done=json.loads((a.prompts/'completion.json').read_text())
    assert done['results_sha256']==digest(a.prompts/'results.jsonl') and done['protocol_sha256']==digest(a.prompts/'protocol.json')
    proto=json.loads((a.prompts/'protocol.json').read_text(encoding='utf-8'))
    records={(r['id'],r['condition']):r for r in read_jsonl(a.prompts/'results.jsonl')}
    subset=proto['manifest'][:a.count]
    assert len(subset)==a.count>0
    seed=proto['seed']
    out=a.out
    out.mkdir(exist_ok=True,parents=True)
    settings=dict(count=a.count,methods=a.methods,conditions=a.conditions,code=digest(__file__),source=done,seed=seed,
        bandwidth_kbps=6,mp3='ffmpeg libmp3lame 128k',filters_hz=[5000,500,[300,8000]],white_std=.001,
        resample_hz=32000,gains=[1.2,.8],weights=FILES,reference='facebookresearch/audiocraft@896ec7c47f5e5d1e5aa1e4b260c4405328bf009d')
    meta=out/'settings.json'
    if meta.exists() and json.loads(meta.read_text())!=json.loads(json.dumps(settings)):raise RuntimeError('different comparison setup')
    dump(meta,settings)
    path=out/'measurements.jsonl'
    results=read_jsonl(path) if path.exists() else []
    seen=set()
    for r in results:
        if digest(out/r['file'])!=r['sha256']:raise ValueError(r['file'])
        seen.add((r['method'],r['id'],r['condition']))
    codec=load_codec(a.extra) if 'encodec' in a.conditions else None
    for method in a.methods:
        print('starting',method,flush=True)
        if method==VM:
            vm=VoiceMark(a.assets,'cpu',a.threads)
            decode=vm.decode
        elif method!='Original':
            encode,decode={AS:load_as,WAV:load_wav,TM:load_tm}[method](a.extra)
        for item in subset:
            uid=item['id']
            conditions=['encodec'] if method=='Original' else a.conditions
            if all((method,uid,c) in seen for c in conditions):continue
            bits=item['watermark'][:10 if method==TM else 16]
            bank=bank_for(bits,a.prompts,uid,seed)
            base=records[(uid,'wm_identity' if method==VM else 'original')]
            assert digest(a.prompts/base['audio'])==base['audio_sha256']
            audio=load_audio(a.prompts/base['audio'])
            if method not in (VM,'Original'):
                prompt=out/method/uid/'prompt.wav'
                save_audio(prompt,encode(audio,bits))
                audio=load_audio(prompt)
            for cond in conditions:
                if (method,uid,cond) in seen:continue
                y=edit(audio,cond,stable_seed(seed,uid+':'+cond),codec)
                dst=out/method/uid/(cond+'.wav')
                save_audio(dst,y)
                row=dict(id=uid,method=method,condition=cond,file=dst.relative_to(out).as_posix(),sha256=digest(dst))
                if method!='Original':
                    prob,pred=decode(load_audio(dst))
                    row.update(watermark=bits,prediction=pred,score=prob,**score(bits,pred,bank))
                results.append(row)
                write_jsonl(path.with_suffix('.tmp'),results)
                path.with_suffix('.tmp').replace(path)
            print(method,uid,len(results),flush=True)
        if method==VM:del decode,vm
        elif method!='Original':del encode,decode
    expected=a.count*sum(1 if m=='Original' else len(a.conditions) for m in a.methods)
    assert len(results)==expected
    dump(out/'complete.json',dict(rows=len(results),sha256=digest(path)))
if __name__=='__main__':main()
