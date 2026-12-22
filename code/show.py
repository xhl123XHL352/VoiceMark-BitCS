"""Render one portable presentation directly from checked run records."""
from pathlib import Path
from statistics import mean
import argparse, json, base64, hashlib
from vmkit.common import digest,read_jsonl,dump,code_fingerprint
def read(path): return json.loads(path.read_text(encoding='utf8'))
def b64(path): return base64.b64encode(path.read_bytes()).decode()
def stats(group):
    good=[x for x in group if x.get('bit_acc') is not None]
    return dict(n=len(group),decoded=len(good),exact=sum(x['message_exact'] for x in group),
        correct=sum(len(x['watermark'])-x['bit_errors'] for x in good),
        bits=sum(len(x['watermark']) for x in good),
        **{m:mean(x[m] for x in good) if good and len(good)==len(group) else None
        for m in ('bit_acc','far_expected','far_optimistic','far_pessimistic')})
def prepare(runs,partial=False):
    base,fx,edit=[runs/k for k in ('libri32','f5_8','edits8')]
    done=read(base/'completion.json')
    assert digest(base/'results.jsonl')==done['results_sha256'] and done['protocol_sha256']==digest(base/'protocol.json')
    rows=read_jsonl(base/'results.jsonl')
    meta=read(base/'protocol.json')
    ids=[r['id'] for r in meta['manifest']]
    assert len(set(ids))==len(ids)==done['samples']
    assert len({r['speaker'] for r in meta['manifest']})==len(ids)
    info={r['id']:r for r in meta['manifest']}
    for r in rows: assert digest(base/r['audio'])==r['audio_sha256']
    result={(r['id'],r['condition']):r for r in rows}
    conditions=['original','wm_identity','codec_reconstruction']
    scores=[[result[i,c]['presence_score'] for i in ids] for c in conditions]
    frames=read(runs/'frames.json')
    clone_meta=read(fx/'protocol.json')
    assert clone_meta['embed_protocol_sha256']==done['protocol_sha256']
    complete=(fx/'decode_completion.json').exists()
    if complete:
        assert read(fx/'decode_completion.json')['results_sha256']==digest(fx/'results.jsonl')
        assert read(fx/'completion.json')['clones_sha256']==digest(fx/'clones.jsonl')
    else: assert partial
    waves=read_jsonl(fx/('results.jsonl' if complete else 'clones.jsonl'))
    audio={(r['id'],r['condition']):r for r in waves}
    pairs=[]
    clones=[]
    for uid in clone_meta['ids']:
        if uid not in frames:
            assert partial
            continue
        item=info[uid]
        part=[]
        assert audio[uid,'f5_wm_prompt']['tts_seed']==audio[uid,'f5_clean_prompt']['tts_seed']
        for pos,key in enumerate(['original','wm_identity','f5_clean_prompt','f5_wm_prompt']):
            r=(result if pos<2 else audio)[uid,key]
            f=frames[uid][key]
            path=(base if pos<2 else fx)/r['audio']
            assert digest(path)==f['sha256']==r['audio_sha256']
            assert r['watermark']==item['watermark']
            if 'prediction' in r:
                assert f['pred']==r['prediction'] and abs(f['score']-r['presence_score'])<.0001
            if pos==3:clones.append(dict(watermark=item['watermark'],**f))
            part.append(dict(wav=b64(path),**f))
        pairs.append(dict(id=uid,speaker=item['speaker'],ref=item['ref_text'],target=item['target_text'],bits=item['watermark'],tracks=part))
    assert pairs
    comparisons=read_jsonl(edit/'measurements.jsonl')
    settings=read(edit/'settings.json')
    assert settings['source']==done and settings['code']==digest(Path(__file__).with_name('compare.py'))
    if (edit/'complete.json').exists():
        assert read(edit/'complete.json')['sha256']==digest(edit/'measurements.jsonl')
    else:assert partial
    n=settings['count']
    methods=['VoiceMark','AudioSeal','Timbre','WavMark']
    tests=['identity','encodec','mp3','resample','boost','duck','low','high','band','white']
    for x in comparisons:assert digest(edit/x['file'])==x['sha256']
    table={}
    for m in methods:
        table[m]={}
        for t in tests:
            group=[x for x in comparisons if x['method']==m and x['condition']==t]
            assert len(set(x['id'] for x in group))==len(group)
            if len(group)==n:assert set(x['id'] for x in group)==set(ids[:n])
            if not partial:assert len(group)==n
            table[m][t]=stats(group)
    q=read(runs/'quality_all.json')
    qc={}
    listen={}
    for name in ('VoiceMark','SpeechTokenizer','AudioSeal','EnCodec'):
        g=[r for r in q['rows'] if r['method']==name and r['id'] in ids[:n]]
        assert len(g)==n==len(set(r['id'] for r in g))
        qc[name]=[mean(r[m] for r in g) for m in ('pesq','si_snr_db','stoi')]
        for r in g:
            u=r['id']
            if name in ['VoiceMark','SpeechTokenizer']:
                p=base/result[u,'wm_identity' if name=='VoiceMark' else 'codec_reconstruction']['audio']
            else:
                p=edit/next(c['file'] for c in comparisons if c['id']==u and
                    (c['method'],c['condition'])==(('AudioSeal','identity') if name=='AudioSeal' else ('Original','encodec')))
            assert digest(p)==r['output_sha256'] and r['original_sha256']==result[u,'original']['audio_sha256']
            if u==ids[0] and name!='VoiceMark':listen[name]=b64(p)
    vb=runs/'vctk12'
    vdone=read(vb/'completion.json')
    assert vdone['results_sha256']==digest(vb/'results.jsonl') and vdone['protocol_sha256']==digest(vb/'protocol.json')
    vrows=read_jsonl(vb/'results.jsonl')
    for r in vrows:assert digest(vb/r['audio'])==r['audio_sha256']
    vstats=stats([r for r in vrows if r['condition']=='wm_identity'])
    vstats.update(speakers=len(set(r['speaker'] for r in vrows)),scores=[[r['presence_score'] for r in vrows if r['condition']==c] for c in conditions],
                  quality=read(runs/'vctk_quality.json')['means'])
    ctrl=runs/'f5_controls'
    assert read(ctrl/'decode.json')['sha256']==digest(ctrl/'results.jsonl')
    assert read(ctrl/'protocol.json')['base']==digest(fx/'protocol.json')
    crows=read_jsonl(ctrl/'results.jsonl')
    for r in crows:
        ref=audio[r['id'],'f5_wm_prompt']
        assert r['tts_seed']==ref['tts_seed'] and r['target_text']==ref['target_text']
        assert digest(ctrl/r['audio'])==r['audio_sha256']
        assert r['prompt_sha256']==next(y['sha256'] for y in comparisons if y['method']==r['method'] and y['condition']=='identity' and y['id']==r['id'])
    for m in methods:
        g=clones if m=='VoiceMark' else [r for r in crows if r['method']==m]
        assert len(g)==n
        table[m]['f5']=stats(g)
    extra={}
    alternate={}
    for bn,title in [('cosy8','CosyVoice'),('mask8','MaskGCT')]:
        path=runs/bn
        if not (path/'decode.json').is_file():continue
        assert read(path/'decode.json')['sha256']==digest(path/'results.jsonl') and read(path/'protocol.json')['source']==done
        oth=read_jsonl(path/'results.jsonl')
        for r in oth:assert digest(path/r['audio'])==r['audio_sha256']
        og=[x for x in oth if x['method']=='VoiceMark']
        clean=[x for x in oth if x['method']=='Original']
        assert len(og)==len(clean)==n
        extra[title]=dict(**stats(og),scores=[[x['score'] for x in g] for g in (clean,og)])
        tag=bn[:-1]
        against=runs/(tag+'_controls')
        if (against/'decode.json').is_file():
            assert read(against/'decode.json')['sha256']==digest(against/'results.jsonl')
            assert read(against/'protocol.json')['source']==done
            controls=read_jsonl(against/'results.jsonl')
            assert len(controls)==3*n
            table['VoiceMark'][tag]=stats(og)
            for m in methods[1:]:
                group=[r for r in controls if r['method']==m]
                assert len(group)==n and {r['id'] for r in group}==set(ids[:n])
                for r in group:
                    uid=r['id']
                    ref=next(x for x in og if x['id']==uid)
                    assert r['tts_seed']==ref['tts_seed'] and r['target_text']==ref['target_text'] and r['ref_text']==ref['ref_text']
                    assert r['watermark']==info[uid]['watermark'][:10 if m=='Timbre' else 16]
                    assert digest(against/r['audio'])==r['audio_sha256']
                    assert r['prompt_sha256']==next(x['sha256'] for x in comparisons if x['method']==m and x['condition']=='identity' and x['id']==uid)
                table[m][tag]=stats(group)
        feats=read(runs/(bn+'_frames.json'))
        alternate[title]=[]
        for sample in pairs:
            uid=sample['id']
            sounds=[]
            for method in ('Original','VoiceMark'):
                row=next(x for x in oth if x['id']==uid and x['method']==method)
                f=feats[uid][method]
                assert f['sha256']==row['audio_sha256'] and row['target_text']==sample['target']
                assert f['pred']==row['prediction'] and abs(f['score']-row['score'])<1e-4
                assert row['prompt_sha256']==sample['tracks'][int(row['positive'])]['sha256']
                sounds.append(dict(wav=b64(path/row['audio']),rate=row['sample_rate'],**f))
            alternate[title].append(sounds)
    qa={}
    for tag,bs,bd in [('libri32',base,done),('vctk12',vb,vdone)]:
        quality=read(runs/('full_'+tag+'.json'))
        comp=runs/('quality_'+tag)
        assert read(comp/'complete.json')['sha256']==digest(comp/'measurements.jsonl')
        assert read(comp/'settings.json')['source']==bd
        refs={(r['id'],r['condition']):r['audio_sha256'] for r in read_jsonl(bs/'results.jsonl')}
        files={(r['id'],r['method'],r['condition']):r for r in read_jsonl(comp/'measurements.jsonl')}
        for r in quality['rows']:
            u=r['id']
            assert refs[u,'original']==r['original_sha256']
            if r['method'] in ('VoiceMark','SpeechTokenizer'):
                assert refs[u,'wm_identity' if r['method']=='VoiceMark' else 'codec_reconstruction']==r['output_sha256']
            else:
                v=files[u,'AudioSeal','identity'] if r['method']=='AudioSeal' else files[u,'Original','encodec']
                assert digest(comp/v['file'])==r['output_sha256']==v['sha256']
        qa[tag]={}
        for name in qc:
            group=[r for r in quality['rows'] if r['method']==name]
            assert len(group)==bd['samples']==len(set(r['id'] for r in group))
            qa[tag][name]=[mean(r[m] for r in group) for m in ('pesq','si_snr_db','stoi')]
    audits={}
    textchecks={}
    for root,kind in [(runs,'upper'),(runs/'sentences','sentence')]:
        if not (root/'clone_audit.json').exists():continue
        audit=read(root/'clone_audit.json')
        assert audit['settings']['reference']==[result[u,'original']['audio_sha256'] for u in ids[:n]]
        audits[kind]={}
        for tag,title in [('f5_8','F5-TTS'),('cosy8','CosyVoice'),('mask8','MaskGCT')]:
            if title+' 水印提示' not in audit['summary']:continue
            path=root/tag
            if tag=='f5_8':assert read(path/'decode_completion.json')['results_sha256']==digest(path/'results.jsonl')
            else:assert read(path/'decode.json')['sha256']==digest(path/'results.jsonl')
            rows=read_jsonl(path/'results.jsonl')
            rr={(x['id'],x['positive']):x for x in rows}
            assert len(rr)==len(rows)==2*n
            if kind=='sentence':
                fr=read(root/(tag+'_frames.json'))
                textchecks[title]=stats([x for x in rows if x['positive']])
                alt=title+' · 句式'
                alternate[alt]=[]
            for i,sample in enumerate(pairs):
                u=sample['id']
                seq=[]
                for pos in [False,True]:
                    r=rr[u,pos]
                    assert r['tts_seed']==audio[u,'f5_wm_prompt']['tts_seed']
                    assert r['prompt_sha256']==sample['tracks'][int(pos)]['sha256']
                    assert r['target_text'].lower().strip('.')==sample['target'].lower().strip('.')
                    assert r['ref_text'].lower().strip('.')==sample['ref'].lower().strip('.')
                    z=audit['rows'][tag+'_'+u+'_'+str(int(pos))]
                    assert z['sha256']==r['audio_sha256']==digest(path/r['audio']) and z['target']==r['target_text']
                    if kind=='sentence':
                        key=(['f5_clean_prompt','f5_wm_prompt'] if tag=='f5_8' else ['Original','VoiceMark'])[int(pos)]
                        f=fr[u][key]
                        assert f['pred']==r['prediction'] and f['sha256']==r['audio_sha256'] and abs(f['score']-r.get('presence_score',r.get('score')))<1e-4
                        t=dict(wav=b64(path/r['audio']),rate=r['sample_rate'],**f)
                        seq.append(t)
                    else:
                        t=sample['tracks'][2+int(pos)] if tag=='f5_8' else alternate[title][i][int(pos)]
                    t.update(audit=z,sentence=kind=='sentence')
                if seq:alternate[alt].append(seq)
            for pos in [False,True]:
                g=[z for z in audit['rows'].values() if z['tag']==tag and z['positive']==pos]
                key=title+(' 水印提示' if pos else ' 原音提示')
                v=audit['summary'][key]
                assert len(g)==v['n']==n and sum(z['edits'] for z in g)==v['edits'] and sum(z['words'] for z in g)==v['words']
                assert abs(mean(z['cosine'] for z in g)-v['cosine'])<1e-6 and sum(z['nearest']==z['id'] for z in g)==v['top1']
                audits[kind][key]=v
    fig=read(runs/'figure3.json')
    u=fig['id']
    assert u==ids[0]
    for name,panel in fig['panels'].items():
        expected=result[u,'original']['audio_sha256'] if name=='Original' else next(r['sha256'] for r in comparisons if r['method']==name and r['condition']=='identity' and r['id']==u)
        assert panel['sha256']==expected and abs(mean(panel['trace'])-panel['score'])<1e-4
        assert len(base64.b64decode(panel['mel']))==80*(1+fig['samples']//160)
    return dict(textchecks=textchecks,audits=audits,figure3=fig,alternate=alternate,qa=qa,vctk=vstats,extra=extra,pairs=pairs,base=stats([result[i,'wm_identity'] for i in ids]),clone=stats(clones),scores=scores,
         n=n,table=table,q=qc,listen=listen,full=q['means'],plan=len(clone_meta['ids']),final=complete and (edit/'complete.json').exists() and len(pairs)==len(clone_meta['ids']))
def build():
    p=argparse.ArgumentParser()
    p.add_argument('runs',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--partial',action='store_true',help='include only measured rows and explicitly mark interim cuts')
    a=p.parse_args()
    value=prepare(a.runs,a.partial)
    if (a.runs/'scale_snapshot.json').exists():
        value['scale']=read(a.runs/'scale_snapshot.json')
    dest=a.out
    dest.parent.mkdir(exist_ok=True,parents=True)
    tpl=Path(__file__).with_name('showcase.html').read_text(encoding='utf8')
    assert tpl.count('/*__PAYLOAD__*/')==1
    dest.write_text(tpl.replace('/*__PAYLOAD__*/',json.dumps(value,separators=(',',':'),ensure_ascii=False,allow_nan=False).replace('<',r'\u003c')),encoding='utf8')
    del value['listen']
    del value['alternate']
    for x in value['figure3']['panels'].values():
        del x['mel'],x['trace']
    value['pairs']=[dict(id=r['id'],tracks=[{k:v for k,v in x.items() if k not in ['wav','frames','mel','peaks']} for x in r['tracks']]) for r in value['pairs']]
    dump(a.runs/'summary.json',value)
    print(dest,dest.stat().st_size,value['clone'],value['q'])
if __name__=='__main__':build()
