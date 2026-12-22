"""Build, validate and merge disjoint 8-utterance jobs for Tables 1 and 3.
No training, no generated or imputed human responses. Python 3.10+, stdlib only.
"""
from pathlib import Path
from vmkit.common import read_jsonl,write_jsonl,digest,dump,stable_seed
from collections import defaultdict
from statistics import mean
import argparse,math,json,random,csv

N={'vctk':2000,'libri':2600}
W=8
METHODS=('VoiceMark','AudioSeal','Timbre','WavMark')
EDIT=('identity','resample','boost','duck','low','high','band','white','mp3','encodec')
MODELS={'f5_8':'F5-TTS','cosy8':'CosyVoice','mask8':'MaskGCT'}
QMETHODS=('VoiceMark','SpeechTokenizer','EnCodec','AudioSeal')
METRICS=('pesq','si_snr_db','stoi')
def read(p):return json.loads(p.read_text(encoding='utf8'))
def expected(data):
    info=read(data/'manifest.json')
    assert not info['author_split'] and info['samples']==sum(N.values()) and info['seed']==2025
    ids=set()
    for k,n in N.items():
        path=data/(k+'.jsonl')
        assert digest(path)==info[k]['sha256']
        rows=read_jsonl(path)
        assert len(rows)==n and n%W==0
        idx={r['id']:r for r in rows}
        for r in rows:
            u=r['id']
            assert u not in ids
            ids.add(u)
            t=idx[r['target_id']]
            assert t['ref_text']==r['target_text']!=r['ref_text'] and t['speaker']!=r['speaker']
            assert r['watermark']==format(random.Random(stable_seed(2025,u)).randrange(65536),'016b')
        for i in range(n//W):
            yield f'{k}-{i:03d}',rows[W*i:W*(i+1)]
    assert len(ids)==4600

def prepare(root,key):
    data=(root/'data').resolve()
    rows=dict(expected(data))[key]
    for r in rows:
        p=(data/r['audio']).resolve()
        assert p.is_relative_to(data) and p.suffix=='.flac' and digest(p)==r['audio_sha256']
        r['audio']=str(p)
    folder=root/'grid'/key
    manifest=folder/'input.jsonl'
    if manifest.exists():
        assert read_jsonl(manifest)==rows,'Job manifest changed'
    else:write_jsonl(manifest,rows)
    print(key,manifest,len(rows),'verified')
    return folder

def verify_file(root,rel,sha):
    p=(root/rel).resolve()
    assert p.is_relative_to(root.resolve()) and digest(p)==sha,(rel,sha)

def measure(bits,pred,uid,r):
    """Recompute independently of the torch-based decoders, including ties."""
    assert r['watermark']==bits and len(bits) in (10,16)
    if pred is None:
        assert r.get('method')=='WavMark' and r['status']=='no_payload' and not r['message_exact']
        assert r['bit_acc'] is None and r['far_expected'] is None
        return [0,0,0,0.,0]
    n=len(bits)
    assert len(pred)==n and set(pred)<={'0','1'}
    w=int(bits,2); v=int(pred,2)
    g=random.Random(stable_seed(2025,uid+(':bank' if n==16 else ':tm')))
    bank=[w]+[x+int(x>=w) for x in g.sample(range((1<<n)-1),99)]
    distances=[(v^x).bit_count() for x in bank]
    e=distances[0];best=min(distances)
    far=1-(e==best)/distances.count(best)
    assert e==r['bit_errors'] and (e==0)==r['message_exact']
    assert abs(r['bit_acc']-(1-e/n))<1e-10 and abs(r['far_expected']-far)<1e-10
    return [n-e,n,int(e==0),far,1]

def records(folder,kind):
    if kind=='embed':
        marker,source,field='completion.json','results.jsonl','results_sha256'
    elif kind=='edits':
        marker,source,field='complete.json','measurements.jsonl','sha256'
    elif kind=='f5_8':
        marker,source,field='decode_completion.json','results.jsonl','results_sha256'
    else:
        marker,source,field='decode.json','results.jsonl','sha256'
    done=read(folder/marker)
    assert done[field]==digest(folder/source)
    rows=read_jsonl(folder/source)
    assert len(rows)==done['rows']
    return rows

def check_job(folder,source,controls=True,*,pilot=False):
    """The legacy internal directory names libri32/edits8 are per-job aliases only."""
    root=folder/'runs'
    base=root/'libri32'
    ref={x['id']:x for x in source}
    assert len(ref)==len(source)==W
    p=read(base/'protocol.json')
    done=read(base/'completion.json')
    assert done['protocol_sha256']==digest(base/'protocol.json') and p['seed']==2025
    assert [r['id'] for r in p['manifest']][:W]==list(ref)
    for x in p['manifest'][:W]:
        for k in ('id','speaker','ref_text','target_text','watermark','audio_sha256'):
            assert x[k]==ref[x['id']][k],(x['id'],k)
    orig={}
    seen=set()
    for r in records(base,'embed'):
        u=r['id']
        if u not in ref:continue
        cond=r['condition']
        assert cond in ('original','wm_identity','codec_reconstruction') and (u,cond) not in seen
        seen.add((u,cond))
        verify_file(base,r['audio'],r['audio_sha256'])
        orig[u,cond]=r['audio_sha256']
        assert r['speaker']==ref[u]['speaker'] and r['positive']==(cond=='wm_identity')
        if r['positive']:measure(ref[u]['watermark'],r['prediction'],u,r)
    assert len(orig)==3*W
    out=[];prompts={}
    def verify(r,experiment,method):
        u=r['id']
        bits=ref[u]['watermark'][:10 if method=='Timbre' else 16]
        val=measure(bits,r['prediction'],u,r)
        out.append((u,experiment,method,*val))
    ed=root/'edits8'
    assert read(ed/'settings.json')['source']==done
    unique=set()
    for r in records(ed,'edits'):
        u=r['id'];m=r['method'];c=r['condition']
        assert u in ref and (u,m,c) not in unique
        unique.add((u,m,c))
        verify_file(ed,r['file'],r['sha256'])
        if m=='Original':
            assert c=='encodec'
            prompts[u,'EnCodec']=r['sha256']
            continue
        assert m in METHODS and c in EDIT
        if c=='identity':prompts[u,m]=r['sha256']
        verify(r,c,m)
    assert len(unique)==W*(1+len(METHODS)*len(EDIT))
    for uid in ref:
        assert orig[uid,'wm_identity']==prompts[uid,'VoiceMark']
        prompts[uid,'Original']=orig[uid,'original']
        prompts[uid,'SpeechTokenizer']=orig[uid,'codec_reconstruction']
    for tag,name in MODELS.items():
        pair=[tag,tag[:-1].rstrip('_')+'_controls'] if controls or tag!='mask8' else [tag]
        for sub in pair:
            which=root/sub
            if sub=='f5_8':
                assert read(which/'protocol.json')['embed_protocol_sha256']==digest(base/'protocol.json')
            elif sub=='f5_controls':
                assert read(which/'protocol.json')['base']==digest(root/'f5_8'/'protocol.json')
            else:assert read(which/'protocol.json')['source']==done
            found=set()
            for r in records(which,sub):
                u=r['id'];src=ref[u]
                m=r.get('method') or ('VoiceMark' if r['positive'] else 'Original')
                assert m in (('Original','VoiceMark') if sub==tag else METHODS[1:])
                assert (u,m) not in found
                found.add((u,m))
                assert r['speaker']==src['speaker'] and r['ref_text']==src['ref_text'] and r['target_text']==src['target_text']
                assert r['tts_seed']==stable_seed(2025,u+':tts') and r['prompt_sha256']==prompts[u,m]
                assert r.get('positive',True)==(m!='Original')
                verify_file(which,r['audio'],r['audio_sha256'])
                if m!='Original':verify(r,name,m)
            assert len(found)==W*(2 if sub==tag else 3)
    qrows=read(root/('quality_all.json' if pilot else 'quality.json'))['rows']
    qs={}
    for r in qrows:
        uid=r['id'];m=r['method']
        if pilot and uid not in ref:continue
        assert uid in ref and m in QMETHODS and (uid,m) not in qs
        assert r['original_sha256']==orig[uid,'original'] and r['output_sha256']==prompts[uid,m]
        v=[r[k] for k in METRICS]
        assert all(map(math.isfinite,v)) and r['aligned_samples']>0
        qs[uid,m]=v
    assert len(qs)==W*len(QMETHODS)
    return out,qs

def summarize(group,full=True):
    test=['F5-TTS','CosyVoice','MaskGCT','encodec','resample','amplitude','filter','white','mp3','identity']
    parts={'amplitude':['boost','duck'],'filter':['band','low','high']}
    results=[]
    for exp in test:
        terms=parts.get(exp,[exp])
        for m in METHODS:
            if not full and exp=='MaskGCT' and m!='VoiceMark':continue
            blocks=[group[t,m] for t in terms]
            assert len({len(b) for b in blocks})==1 and blocks[0]
            n=len(blocks[0])
            decoded=sum(z[4] for b in blocks for z in b)
            total=n*len(terms)
            ok=decoded==total
            bits=sum(z[1] for b in blocks for z in b)
            cor=sum(z[0] for b in blocks for z in b)
            acc=cor/bits if ok else None
            far=mean(z[3] for b in blocks for z in b) if ok else None
            results.append(dict(experiment=exp,method=m,n_utterances=n,n_conditions=len(terms),
                decoded=decoded,attempts=total,correct=cor if ok else None,bits=bits if ok else None,
                bit_acc=acc,far_expected=far,exact=sum(z[2] for b in blocks for z in b)))
    return results

def export_csv(file,rows):
    tmp=file.with_suffix('.part')
    with tmp.open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]))
        writer.writeheader();writer.writerows(rows)
    tmp.replace(file)

def comparison(table,quality):
    """One record per reference metric. Never subtract a missing observation."""
    target=read(Path(__file__).resolve().parent/'configs/paper_targets.json')
    measures={(v['experiment'],v['method']):v for v in table}
    assert len(measures)==len(table)
    out=[]
    def row(idx,exp,m,metric,published,observed,status,scope,n,attempts,decoded,notes,pm=None):
        diff=None if observed is None else round(observed-published,8)
        out.append(dict(table=idx,experiment=exp,method=m,metric=metric,corpus=scope,
            paper=published,paper_plus_minus=pm,measured=observed,delta=diff,status=status,
            n_utterances=n,attempts=attempts,decoded=decoded,note=notes,source=target['source']))
    scope='LibriSpeech-8' if 'libri32' in quality else 'independent-grid'
    def mark(idx,exp,m,pair):
        v=measures.get((exp,m))
        notes=[]
        if exp=='filter':notes.append('低通、高通、带通等权')
        if exp=='amplitude':notes.append('幅度乘 1.2 与 0.8 等权')
        if m=='Timbre':notes.append('公开实现使用 10 位')
        if idx==2 and m=='VoiceMark':notes.append('复用表 1 的 CosyVoice 组，未重训')
        if v is None:
            status='缺少对应消融权重' if idx==2 else '尚无完整结果'
            n=attempts=decoded=None
        else:
            n,attempts,decoded=v['n_utterances'],v['attempts'],v['decoded']
            status='独立样本实测' if decoded==attempts else '有未解出载荷的样本，整组指标留空'
        for k,key,ref in zip(('ACC','FAR'),('bit_acc','far_expected'),pair):
            msg=notes+(['100 个候选，最小距离并列时取期望'] if k=='FAR' and v is not None else [])
            row(idx,exp,m,k,ref,v[key] if v else None,status,scope,n,attempts,decoded,'。'.join(msg))
    for m,items in target['table1'].items():
        for exp,pair in items.items():mark(1,exp,m,pair)
    for m,pair in target['table2'].items():mark(2,'CosyVoice',m,pair)
    for m,values in target['table3'].items():
        for corpus,items in quality.items():
            n,vals=items[m]
            assert n>0 and len(vals)==3 and all(map(math.isfinite,vals))
            for k,ref,v in zip(('PESQ','SI-SNR','STOI'),values,vals):
                row(3,'quality',m,k,ref,v,'独立样本实测',corpus,n,n,None,'16 kHz，共同前缀对齐')
        row(3,'quality',m,'SMOS',values[3],None,'未进行真人听评','',None,None,None,'',values[4])
    return out

def pilot_comparison(path):
    table=audit_pilot(path)
    summary=read(path/'runs/summary.json')
    q={corpus:{m:({'libri32':32,'vctk12':12}[corpus],v) for m,v in group.items()}
       for corpus,group in summary['qa'].items()}
    return comparison(table,q)

def sign(root,key,rows):
    folder=root/'grid'/key
    enrolled=read_jsonl(folder/'input.jsonl')
    assert len(enrolled)==W
    for r,x in zip(enrolled,rows):
        assert all(r[k]==v for k,v in x.items() if k!='audio')
        verify_file(root/'data',x['audio'],x['audio_sha256'])
    assert len(read(folder/'runs/libri32/protocol.json')['manifest'])==W
    out,qs=check_job(folder,rows)
    assert len(out)==W*(len(EDIT)+len(MODELS))*len(METHODS)
    return dict(key=key,ids=[r['id'] for r in rows],watermark=out,
        quality=[[u,m]+v for (u,m),v in qs.items()],
        script=digest(__file__),inputs=digest(folder/'input.jsonl'))

def merge(root,partial=False):
    grid=root/'grid'
    expected_jobs=dict(expected(root/'data'))
    for p in grid.glob('*/checked.json'):
        assert p.parent.name in expected_jobs
    merged=defaultdict(list);quality=defaultdict(list);speakers=set();signed={}
    for key,rows in expected_jobs.items():
        path=grid/key/'checked.json'
        if not path.exists():
            if partial:continue
            raise RuntimeError('Missing validated job '+key)
        original=read(path)
        proof=sign(root,key,rows)
        assert json.loads(json.dumps(proof))==original,key
        signed[key]=digest(path)
        speakers.update(r['speaker'] for r in rows)
        for uid,exp,m,*values in proof['watermark']:merged[exp,m].append(values)
        for uid,m,*values in proof['quality']:quality[m].append(values)
    if not signed:raise RuntimeError('No finished grid jobs')
    n=W*len(signed)
    assert len(merged)==52 and all(len(g)==n for g in merged.values())
    assert len(quality)==4 and all(len(g)==n for g in quality.values())
    tab1=summarize(merged)
    tab3=[dict(method=m,n=n,**{k:mean(v[i] for v in quality[m]) for i,k in enumerate(METRICS)}) for m in QMETHODS]
    result=dict(complete=n==4600,author_split=False,utterances=n,speakers=len(speakers),jobs=signed,table1=tab1,table3_objective=tab3)
    dest=grid/('full' if n==4600 else 'partial')
    dest.mkdir(exist_ok=True)
    export_csv(dest/'table1.csv',tab1)
    export_csv(dest/'table3_objective.csv',tab3)
    q={v['method']:(n,[v[k] for k in METRICS]) for v in tab3}
    export_csv(dest/'paper_comparison.csv',comparison(tab1,{'independent-grid':q}))
    dump(dest/'summary.json',result)
    print(dest,n,'utterances',len(speakers),'speakers',len(signed),'jobs')
    return result

def audit_pilot(path):
    """Independently re-aggregate the existing small experiment, outside scale/grid."""
    r=path/'runs'
    include=(r/'mask_controls/decode.json').is_file()
    source=read(r/'libri32/protocol.json')['manifest'][:W]
    out,qs=check_job(path,source,include,pilot=True)
    groups=defaultdict(list)
    for uid,exp,m,*v in out:groups[exp,m].append(v)
    summary=read(r/'summary.json')
    table=summarize(groups,include)
    mapping={'CosyVoice':'cosy','F5-TTS':'f5','MaskGCT':'mask'}
    for row in table:
        label=row['experiment'];m=row['method']
        if label=='MaskGCT' and not include:
            old=summary['extra']['MaskGCT']
        elif label in ('amplitude','filter'):
            keys=['boost','duck'] if label=='amplitude' else ['low','high','band']
            old={k:mean(z) if all(x is not None for x in z) else None for k in ('bit_acc','far_expected')
                 for z in [[summary['table'][m][t][k] for t in keys]]}
        else:old=summary['table'][m][mapping.get(label,label)]
        for metric in ('bit_acc','far_expected'):
            a,b=old[metric],row[metric]
            assert a==b or (a is not None and b is not None and abs(a-b)<1e-10),(label,m,metric,a,b)
    assert len(qs)==32
    for m in QMETHODS:
        for k,expected_value in zip(METRICS,summary['q'][m]):
            actual=mean(v[METRICS.index(k)] for (uid,name),v in qs.items() if name==m)
            assert abs(actual-expected_value)<1e-8
    print('Pilot only:',len(out),'watermarked observations,',len(qs),'objective pairs,',len(table),'groups checked. MaskGCT controls:',include)
    return table

def main():
    if not __debug__:raise RuntimeError('Do not run with -O')
    p=argparse.ArgumentParser()
    p.add_argument('action',choices=['list','prepare','check','merge','pilot','compare','verify-inputs'])
    p.add_argument('key',nargs='?')
    p.add_argument('--root',type=Path,default=Path('scale'))
    p.add_argument('--partial',action='store_true')
    a=p.parse_args()
    if a.action=='pilot':audit_pilot(Path('.'));return
    if a.action=='compare':
        export_csv(Path('paper_comparison.csv'),pilot_comparison(Path('.')))
        return
    if a.action=='merge':merge(a.root,a.partial);return
    jobs=dict(expected(a.root/'data'))
    if a.action=='verify-inputs':
        for rows in jobs.values():
            for r in rows:verify_file(a.root/'data',r['audio'],r['audio_sha256'])
        print(len(jobs),'disjoint jobs,',sum(map(len,jobs.values())),'verified audio files')
        return
    if a.action=='list':print('\n'.join(jobs));return
    if a.key not in jobs:raise SystemExit('Job must be listed by paper_grid.py list')
    folder=prepare(a.root,a.key)
    if a.action=='check':
        signed=sign(a.root,a.key,jobs[a.key])
        dump(folder/'checked.json',signed)
        print(a.key,'passed',len(signed['watermark']),len(signed['quality']))
if __name__=='__main__':main()
