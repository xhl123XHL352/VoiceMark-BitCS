"""F5-TTS paired controls for Table 1. Reuse the immutable clean continuation per utterance."""
from pathlib import Path
import json, argparse, time
import torch, soundfile as sf
from vmkit.common import read_jsonl,write_jsonl,digest,dump,stable_seed
from vmkit.assets import verify_group
from vmkit.model import load_audio
from compare import load_as,load_tm,load_wav,bank_for,score

def read(p):return json.loads(p.read_text(encoding='utf8'))
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('action',choices=['synthesize','decode'])
    ap.add_argument('--runs',type=Path,default=Path('runs'))
    ap.add_argument('--assets',type=Path,default=Path('assets'))
    ap.add_argument('--extra',type=Path,default=Path('assets/extra'))
    ap.add_argument('--device',default='cpu',choices=['cpu','cuda'])
    ap.add_argument('--threads',type=int,default=6)
    a=ap.parse_args()
    torch.set_num_threads(a.threads)
    root=a.runs
    base,fx,edits,out=[root/s for s in ['libri32','f5_8','edits8','f5_controls']]
    out.mkdir(parents=True,exist_ok=True)
    config=read(fx/'protocol.json')
    assert config['embed_protocol_sha256']==digest(base/'protocol.json')
    assert digest(fx/'protocol.json')==read(fx/'completion.json')['protocol_sha256']
    assert digest(fx/'clones.jsonl')==read(fx/'completion.json')['clones_sha256']
    support=read_jsonl(edits/'measurements.jsonl')
    sources={(r['method'],r['id']):r for r in support if r['condition']=='identity'}
    refs={r['id']:r for r in read_jsonl(fx/'clones.jsonl') if r['positive']}
    methods=['AudioSeal','Timbre','WavMark']
    seed=read(base/'protocol.json')['seed']
    meta=dict(code=digest(__file__),base=digest(fx/'protocol.json'),edit_settings=digest(edits/'settings.json'),device=a.device,methods=methods,
              prompt_policy='identity WAV from compare.py; reuse paired clean synth from f5_8; same speaker, prompt text, target text and seed')
    if (out/'protocol.json').exists():assert read(out/'protocol.json')==meta
    else:dump(out/'protocol.json',meta)
    if a.action=='synthesize':
        from f5_tts.api import F5TTS
        import importlib.metadata
        assert importlib.metadata.version('f5-tts')==config['f5_package']
        for k in ('f5','vocos'):assert verify_group(a.assets/k,k)==config[k+'_assets']
        f=F5TTS(model=config['f5_model'],ckpt_file=str(a.assets/'f5/F5TTS_Base/model_1200000.safetensors'),vocab_file=str(a.assets/'f5/F5TTS_Base/vocab.txt'),vocoder_local_path=str(a.assets/'vocos'),device=a.device)
        dst=out/'clones.jsonl'
    else:
        assert read(edits/'complete.json')['sha256']==digest(edits/'measurements.jsonl')
        dst=out/'results.jsonl'
        generated=read_jsonl(out/'clones.jsonl')
        assert digest(out/'clones.jsonl')==read(out/'synthesize.json')['sha256']
        bykey={(s['method'],s['id']):s for s in generated}
    rows=read_jsonl(dst) if dst.exists() else []
    seen=set()
    for r in rows:
        assert digest(out/r['audio'])==r['audio_sha256'] and sources[r['method'],r['id']]['sha256']==r['prompt_sha256']
        seen.add((r['method'],r['id']))
    for m in methods:
        if a.action=='decode':
            _,decoder={'AudioSeal':load_as,'Timbre':load_tm,'WavMark':load_wav}[m](a.extra)
        for uid in config['ids']:
            if (m,uid) in seen:continue
            if (m,uid) not in sources:
                sources.update({(r['method'],r['id']):r for r in read_jsonl(edits/'measurements.jsonl') if r['condition']=='identity'})
            src=sources[m,uid]
            ref=refs[uid]
            inp=edits/src['file']
            assert digest(inp)==src['sha256']
            if a.action=='synthesize':
                start=time.perf_counter()
                y,sr,_=f.infer(ref_file=str(inp.resolve()),ref_text=ref['ref_text'],gen_text=ref['target_text'],nfe_step=config['steps'],seed=ref['tts_seed'],speed=config['speed'],remove_silence=False)
                path=out/(m+'_'+uid+'.wav')
                sf.write(path,y,sr,subtype='PCM_16')
                row=dict(id=uid,method=m,watermark=src['watermark'],prompt_sha256=src['sha256'],audio=path.name,audio_sha256=digest(path),
                         speaker=ref['speaker'],tts_seed=ref['tts_seed'],ref_text=ref['ref_text'],target_text=ref['target_text'],seconds=time.perf_counter()-start)
            else:
                row=bykey[m,uid]
                assert digest(out/row['audio'])==row['audio_sha256'] and row['prompt_sha256']==src['sha256']
                with torch.inference_mode():prob,pred=decoder(load_audio(out/row['audio'],60))
                row.update(score=prob,prediction=pred,**score(src['watermark'],pred,bank_for(src['watermark'],base,uid,seed)))
            rows.append(row)
            write_jsonl(dst.with_suffix('.tmp'),rows);dst.with_suffix('.tmp').replace(dst)
            print(len(rows),m,uid,row.get('status','synthesized'),flush=True)
    assert len(rows)==len(config['ids'])*len(methods)
    dump(out/(a.action+'.json'),dict(rows=len(rows),sha256=digest(dst)))
if __name__=='__main__':main()
