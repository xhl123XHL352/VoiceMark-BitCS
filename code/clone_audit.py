"""Supplemental English content check with Whisper base.en and CAMPPlus speaker embeddings."""
import argparse, re, os, json, statistics, urllib.request
from pathlib import Path
import torch, numpy as np, soundfile as sf, torchaudio, onnxruntime as ort
import whisper
from vmkit.common import read_jsonl,digest,dump
from fetch_other import lock,valid
URL='https://openaipublic.azureedge.net/main/whisper/models/25a8566e1d0c1e2231d1c762132cd20e0f96a85d16145c3a00adf5d1ac670ead/base.en.pt'
def read(p):return json.loads(p.read_text(encoding='utf8'))
def words(t):return re.findall('[A-Z0-9]+',t.upper().replace("'","").replace("’",""))
def edits(text,hyp):
    a,b=words(text),words(hyp)
    v=list(range(len(b)+1))
    for i,w in enumerate(a,1):
        u=[i]
        for j,g in enumerate(b,1):
            u.append(min(u[-1]+1,v[j]+1,v[j-1]+int(w!=g)))
        v=u
    return v[-1],len(a)
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--runs',type=Path,default=Path('runs'))
    ap.add_argument('--camp',type=Path,default=Path('assets/cosy/campplus.onnx'))
    ap.add_argument('--weights',type=Path,default=Path('assets/base.en.pt'))
    a=ap.parse_args()
    torch.set_num_threads(3)
    assert valid(a.camp,next(f for f in lock['cosy']['files'] if f['rfilename']=='campplus.onnx'))
    if not a.weights.exists():
        a.weights.parent.mkdir(exist_ok=True,parents=True)
        tmp=a.weights.with_suffix('.part')
        urllib.request.urlretrieve(URL,tmp)
        assert digest(tmp)==URL.split('/')[-2]
        tmp.replace(a.weights)
    assert digest(a.weights)==URL.split('/')[-2]
    model=whisper.load_model(str(a.weights),device='cpu')
    cfg=ort.SessionOptions()
    cfg.intra_op_num_threads=2;cfg.inter_op_num_threads=1
    session=ort.InferenceSession(str(a.camp),cfg,providers=['CPUExecutionProvider'])
    def load(path):
        sig,sr=sf.read(path,dtype='float32')
        assert sig.ndim==1
        x=torch.from_numpy(sig)
        if sr!=16000:x=torchaudio.functional.resample(x,sr,16000)
        return x
    def emb(x):
        f=torchaudio.compliance.kaldi.fbank(x[None],num_mel_bins=80,dither=0,sample_frequency=16000)
        f-=f.mean(dim=0,keepdim=True)
        out=session.run(None,{session.get_inputs()[0].name:f.unsqueeze(0).numpy()})[0].flatten()
        return out/np.linalg.norm(out)
    b=a.runs/'libri32'
    refs={}
    for r in read_jsonl(b/'results.jsonl'):
        if r['condition']!='original':continue
        assert digest(b/r['audio'])==r['audio_sha256']
        refs[r['id']]=r
    ids=[r['id'] for r in read(b/'protocol.json')['manifest'][:8]]
    E=np.stack([emb(load(b/refs[x]['audio'])) for x in ids])
    settings=dict(code=digest(__file__),camp=digest(a.camp),whisper=digest(a.weights),reference=[refs[k]['audio_sha256'] for k in ids])
    out=a.runs/'clone_audit.json'
    state=read(out) if out.exists() else dict(settings=settings,rows={},summary={})
    assert state['settings']==settings
    for tag,title in [('f5_8','F5-TTS'),('cosy8','CosyVoice'),('mask8','MaskGCT')]:
        path=a.runs/tag
        if not (path/'results.jsonl').exists():continue
        assert digest(path/'results.jsonl')==(read(path/'decode_completion.json')['results_sha256'] if tag=='f5_8' else read(path/'decode.json')['sha256'])
        for r in read_jsonl(path/'results.jsonl'):
            uid=r['id']
            sha=r['audio_sha256']
            assert digest(path/r['audio'])==sha and r['ref_text']!=r['target_text']
            key=tag+'_'+uid+'_'+str(int(r['positive']))
            if key in state['rows']:
                assert sha==state['rows'][key]['sha256']
                continue
            x=load(path/r['audio'])
            scores=E@emb(x)
            i=ids.index(uid)
            hyp=model.transcribe(x,language='en',task='transcribe',fp16=False,verbose=None,temperature=0.0,condition_on_previous_text=False)['text'].strip()
            err,n=edits(r['target_text'],hyp)
            state['rows'][key]=dict(id=uid,tag=tag,positive=r['positive'],sha256=sha,target=r['target_text'],text=hyp,
                edits=err,words=n,cosine=float(scores[i]),others=float(np.delete(scores,i).mean()),nearest=ids[int(np.argmax(scores))])
            print(tag,uid,err,n,round(float(scores[i]),3),flush=True)
            dump(out,state)
        for pos in [False,True]:
            group=[x for x in state['rows'].values() if x['tag']==tag and x['positive']==pos]
            assert len(group)==8 and set(x['id'] for x in group)==set(ids)
            state['summary'][title+(' 水印提示' if pos else ' 原音提示')]=dict(
                n=len(group),edits=sum(x['edits'] for x in group),words=sum(x['words'] for x in group),
                cosine=statistics.mean(x['cosine'] for x in group),others=statistics.mean(x['others'] for x in group),
                top1=sum(x['id']==x['nearest'] for x in group))
        dump(out,state)
if __name__=='__main__':main()
