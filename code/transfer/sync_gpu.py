"""Validate the GPU run against the local source manifest before adding it to the snapshot."""
import zipfile,sys,json,hashlib,math
from pathlib import Path
here=Path(__file__).resolve().parent
pkg=here.parent
sys.path.insert(0,str(pkg))
from scale_report import validate,read,read_jsonl,stats,digest,dump,collect
from vmkit.common import code_fingerprint
assert __debug__
mode,sha=sys.argv[1:3]
f=here/('export_'+mode+'.zip')
assert mode in ('part','final') and digest(f)==sha.lower()
scale=pkg/'scale'
out=scale/'direct'
metadata=read(scale/'data/manifest.json')
cpu=read(out/'vctk/protocol.json')
assert cpu['code']==digest(pkg/'scale_eval.py') and cpu['core']==code_fingerprint()
assert cpu['device']=='cpu' and cpu['seed']==2025 and cpu['threads']==3
pairs=[]
with zipfile.ZipFile(f) as z:
    assert z.testzip() is None
    for folder,ds in [('pilot','vctk'),('libri','libri')]:
        manifest=scale/'data'/(ds+'.jsonl')
        inputs=read_jsonl(manifest)
        assert metadata[ds]['sha256']==digest(manifest)
        gpu=json.loads(z.read(folder+'/protocol.json'))
        assert gpu==dict(cpu,device='cuda',torch='2.7.1+cu128',corpus=ds,manifest=metadata[ds])
        records=[json.loads(r) for r in z.read(folder+'/records.jsonl').splitlines()]
        assert len(records)==len({r['id'] for r in records}) and 0<len(records)<=len(inputs)
        for i,r in enumerate(records):
            assert r['corpus']==ds
            validate(inputs[i],r,i)
            if folder=='pilot':
                ref=read(out/'vctk/records'/(r['id']+'.json'))
                validate(inputs[i],ref,i)
                assert all(ref[k]==r[k] for k in ['original_sha256','prediction','clean_prediction','far_expected','input_sha256','bit_errors','message_exact','watermark'])
                assert all((ref[k]>=.01)==(r[k]>=.01) for k in ('score','clean_score'))
                pairs.append(dict(cpu=ref,gpu=r))
        if folder=='pilot':assert len(pairs)==4
        print(folder,stats(records,4 if folder=='pilot' else 2600))
assert len(records)==2600 if mode=='final' else True
def save(p,rec):
    if p.exists():assert read(p)==rec
    else:dump(p,rec)
if '--inspect' in sys.argv:sys.exit(0)
if mode=='final':
    save(pkg/'runs/gpu_check.json',dict(gpu='NVIDIA A800-SXM4-80GB',cpu_protocol=cpu,gpu_protocol=gpu,pairs=pairs,libri=stats(records,2600),transfer_sha256=digest(f)))
save(out/'libri/protocol.json',gpu)
for r in records:save(out/'libri/records'/(r['id']+'.json'),r)
rows,s=collect(scale,mode=='final')
print('verified',s)
