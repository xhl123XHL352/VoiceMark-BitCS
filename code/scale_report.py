"""Audit the long run with only Python's standard library. Report only finished samples."""
from pathlib import Path
from vmkit.common import digest,dump,stable_seed,read_jsonl,write_jsonl
import argparse,json,statistics,math,random,hashlib,collections,csv
def read(p):return json.loads(p.read_text(encoding='utf8'))
def validate(row,rec,i):
    assert rec['id']==row['id'] and rec['input_sha256']==row['audio_sha256'] and rec['watermark']==row['watermark']
    assert rec['index']==i and row['speaker']==rec['speaker']
    w=int(rec['watermark'],2);pred=int(rec['prediction'],2)
    assert len(rec['prediction'])==len(rec['watermark'])==len(rec['clean_prediction'])==16
    assert 0<=rec['score']<=1 and 0<=rec['clean_score']<=1 and math.isfinite(rec['si_snr'])
    rng=random.Random(stable_seed(2025,row['id']+':bank'))
    bank=[w]+[x+int(x>=w) for x in rng.sample(range(65535),99)]
    ds=[(k^pred).bit_count() for k in bank]
    errors=ds[0]
    assert errors==rec['bit_errors'] and rec['message_exact']==int(errors==0)
    assert abs(rec['bit_acc']-(1-errors/16))<1e-10
    assert abs(rec['far_expected']-(1-(errors==min(ds))/ds.count(min(ds))))<1e-10
def stats(rr,total):
    n=len(rr)
    return dict(n=n,total=total,complete=n==total,speakers=len(set(x['speaker'] for x in rr)),
        correct=16*n-sum(r['bit_errors'] for r in rr),exact=sum(r['message_exact'] for r in rr),
        bit_acc=statistics.mean(r['bit_acc'] for r in rr),far_expected=statistics.mean(r['far_expected'] for r in rr),
        clean_001=sum(r['clean_score']>=.01 for r in rr),wm_001=sum(r['score']>=.01 for r in rr),
        si_snr=statistics.mean(r['si_snr'] for r in rr))
def collect(root,strict=True):
    meta=read(root/'data/manifest.json')
    data=[];summary={}
    for name in ['vctk','libri']:
        folder=root/'direct'/name
        manifest=root/'data'/(name+'.jsonl')
        assert meta[name]['sha256']==digest(manifest)
        samples=read_jsonl(manifest)
        assert len(samples)==meta[name]['samples']
        if (folder/'protocol.json').exists():assert read(folder/'protocol.json')['manifest']==meta[name]
        rr=[]
        for i,r in enumerate(samples):
            p=folder/'records'/(r['id']+'.json')
            if not p.exists():
                if strict:raise RuntimeError('Run incomplete at '+r['id'])
                continue
            x=read(p)
            assert x['corpus']==name
            validate(r,x,i)
            rr.append(x)
        if rr:summary[name]=stats(rr,len(samples))
        data+=rr
    assert 0<len(data)<=4600
    summary['overall']=stats(data,4600)
    return data,summary
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--root',type=Path,default=Path('scale'))
    ap.add_argument('--partial',action='store_true')
    ap.add_argument('--snapshot',type=Path,help='Save a consistent copy for the report and the offline demo')
    a=ap.parse_args()
    rows,s=collect(a.root,not a.partial)
    with (a.root/'direct.csv').open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    write_jsonl(a.root/'direct.jsonl',rows)
    dump(a.root/'direct.json',s)
    if a.snapshot:
        import shutil
        a.snapshot.mkdir(parents=True,exist_ok=True)
        for ext in ('csv','jsonl','json'):
            shutil.copyfile(a.root/('direct.'+ext),a.snapshot/('scale_snapshot.'+ext))
    print(s)
if __name__=='__main__':main()
