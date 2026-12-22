"""Pack GPU results after validating record identities and deterministic attribution."""
import os,sys,io,json,hashlib,zipfile,time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from scale_report import validate,read,read_jsonl,stats,digest
D=Path(sys.argv[1])
dest=D/'results'
mode=sys.argv[2]
assert __debug__ and mode in ('part','final')
buf=io.BytesIO()
with zipfile.ZipFile(buf,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=3) as z:
    for name,ds,N in [('pilot','vctk',4),('libri','libri',2600)]:
        p=dest/name
        sources=read_jsonl(D/'inputs/data'/(ds+'.jsonl'))
        meta=read(p/'protocol.json')
        assert meta['manifest']==read(D/'inputs/data/manifest.json')[ds] and meta['device']=='cuda'
        z.writestr(name+'/protocol.json',(p/'protocol.json').read_bytes())
        with ThreadPoolExecutor(8) as pool:
            rows=sorted(pool.map(read,(p/'records').glob('*.json')),key=lambda r:r['index'])
        assert len(rows)==N if mode=='final' or name=='pilot' else 0<len(rows)<=N
        for i,x in enumerate(rows):
            assert x['corpus']==ds
            validate(sources[i],x,i)
        z.writestr(name+'/records.jsonl',''.join(json.dumps(x)+'\n' for x in rows))
        print(name,stats(rows,N))
out=dest/('export_'+mode+'.zip')
out.write_bytes(buf.getvalue())
print(len(buf.getvalue()),hashlib.sha256(buf.getvalue()).hexdigest())
