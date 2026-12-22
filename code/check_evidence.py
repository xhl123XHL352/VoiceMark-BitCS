"""Verify evidence hashes and recompute per-record Hamming metrics with the standard library."""
from pathlib import Path
from collections import Counter
import hashlib,json,sys,math
from vmkit.common import read_jsonl,digest,stable_seed
import random
def read(p):return json.loads(p.read_text(encoding='utf8'))
def check(root):
    root=Path(root)
    if (root/'SHA256SUMS').exists():
        for l in (root/'SHA256SUMS').read_text(encoding='utf8').splitlines():
            sha,p=l.split('  ',1)
            path=(root/p).resolve()
            assert path.is_relative_to(root.resolve()) and digest(path)==sha,p
    runs=root/'runs'
    count=Counter()
    for folder,filename in [('sentences/f5_8','results'),('sentences/cosy8','results'),('libri32','results'),('vctk12','results'),('f5_8','results'),('f5_controls','results'),('edits8','measurements'),
                            ('quality_libri32','measurements'),('quality_vctk12','measurements'),('cosy8','results'),('mask8','results'),('cosy_controls','results'),('mask_controls','results')]:
        base=runs/folder
        if folder.startswith('sentences/') and not base.exists():continue
        if folder in ['cosy8','mask8','cosy_controls','mask_controls'] and not base.exists():continue
        parent='vctk12' if folder in ('vctk12','quality_vctk12') else 'libri32'
        seen=set()
        rows=read_jsonl(base/(filename+'.jsonl'))
        for r in rows:
            key=(r['id'],r.get('method'),r.get('condition'))
            assert key not in seen,key
            seen.add(key)
            path=base/r.get('file',r.get('audio'))
            assert digest(path)==r.get('sha256',r.get('audio_sha256')),path
            count[folder]+=1
            if r.get('positive') is False or r.get('method')=='Original':continue
            if r['prediction'] is None:
                assert r['status']=='no_payload' and r['message_exact']==0 and r['bit_acc'] is None and r['far_expected'] is None
                continue
            w=r['watermark']
            if len(w)==16:bank=read(runs/parent/'candidates'/(r['id']+'.json'))
            else:
                assert len(w)==10 and r['method']=='Timbre'
                rng=random.Random(stable_seed(2025,r['id']+':tm'))
                bank=[w]+[format(v,'010b') for v in rng.sample([i for i in range(1024) if i!=int(w,2)],99)]
            assert bank[0]==w and len(set(bank))==100 and len(r['prediction'])==len(w)
            dist=[(int(s,2)^int(r['prediction'],2)).bit_count() for s in bank]
            acc=1-dist[0]/len(w)
            far=1-(dist[0]==min(dist))/dist.count(min(dist))
            assert abs(acc-r['bit_acc'])<1e-10 and abs(far-r['far_expected'])<1e-10
            assert int(dist[0]==0)==r['message_exact'] and dist[0]==r['bit_errors']
        need={'libri32':96,'vctk12':36,'f5_8':16,'f5_controls':24,'edits8':328,'quality_libri32':96,'quality_vctk12':36,'cosy8':16,'mask8':16,'cosy_controls':24,'mask_controls':24}
        assert count[folder]==need[folder.split('/')[-1]]
    if (runs/'scale_snapshot.json').exists():
        from scale_report import validate,stats
        meta=read(runs/'scale_snapshot.json')
        raw=read_jsonl(runs/'scale_snapshot.jsonl')
        assert len(raw)==len({x['id'] for x in raw})
        assert meta['overall']==stats(raw,4600)
        for k,n in [('vctk',2000),('libri',2600)]:
            data=[x for x in raw if x['corpus']==k]
            if not data:
                assert k not in meta
                continue
            info=read_jsonl(root/'scale'/'data'/(k+'.jsonl'))
            assert len(info)==n and meta[k]==stats(data,n)
            for x in data:validate(info[x['index']],x,x['index'])
            count['direct_'+k]=len(data)
    print('Verified checksum and prediction records',dict(count))
if __name__=='__main__':check(Path(sys.argv[1] if len(sys.argv)>1 else '.'))
