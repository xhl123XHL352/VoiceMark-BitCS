"""Independent sample matching corpus and speaker counts only. Never call this the author split."""
import collections,hashlib,random,io,zipfile,struct,zlib,tarfile,json,sys,time,threading,concurrent.futures,argparse
import urllib.request
from pathlib import Path
import soundfile as sf
from vmkit.common import stable_seed,digest,write_jsonl,read_jsonl,dump
from vmkit.data import bitstring
from vmkit.download_data import SHA256
VURL='https://datashare.ed.ac.uk/bitstreams/535f4286-e54c-4038-838c-a02285e32cb2/download'
CD=11734391133
SIZE=11747302977
INDEX='ff07294e20e89207c2620a5fb0ce8a404478268b80788ce29c6c9837ce2fafac'
TAR={'test-clean':SHA256,'test-other':'d09c181bba5cf717b3dee7d4d592af11a3ee3a09e08ae025c5506f6ebe961c29'}
def checkbytes(data,sha):assert hashlib.sha256(data).hexdigest()==sha
def fetch(start,end,cache):
    cache.mkdir(parents=True,exist_ok=True)
    p=cache/(str(start)+'-'+str(end)+'.bin')
    if p.exists() and p.stat().st_size==end-start:return p.read_bytes()
    for i in range(12):
        try:
            req=urllib.request.Request(VURL,headers={'Range':'bytes=%d-%d'%(start,end-1)})
            with urllib.request.urlopen(req,timeout=60) as resp:
                assert resp.status==206 and resp.headers['Content-Range']==f'bytes {start}-{end-1}/{SIZE}'
                data=resp.read()
                assert len(data)==end-start
            p.write_bytes(data)
            return data
        except Exception:
            if i==11:raise
            time.sleep(i+1)
def entry(x,buf,start):
    offset=x.header_offset+CD-start
    assert buf[offset:offset+4]==b'PK\x03\x04'
    p=offset+30+sum(struct.unpack_from('<HH',buf,offset+26))
    data=buf[p:p+x.compress_size]
    if x.compress_type==8:data=zlib.decompress(data,-15)
    assert len(data)==x.file_size and zlib.crc32(data)==x.CRC
    return data
def materialize(root,part,uid,source,sp,text,blob):
    info=sf.info(io.BytesIO(blob))
    assert info.channels==1 and 0.5<=info.duration<=30
    file=Path(part)/(uid+'.flac')
    p=root/file
    p.parent.mkdir(exist_ok=True,parents=True)
    sha=hashlib.sha256(blob).hexdigest()
    if not p.exists():p.write_bytes(blob)
    assert digest(p)==sha
    return dict(id=uid,audio=file.as_posix(),speaker=sp,source=source,ref_text=text,watermark=bitstring(2025,uid),
                duration=info.duration,audio_sha256=sha)
def vctk(a):
    cache=a.cache
    raw=fetch(CD,SIZE,cache)
    checkbytes(raw,INDEX)
    entries=zipfile.ZipFile(io.BytesIO(raw)).infolist()
    data=fetch(0,4800000,cache)
    scripts={Path(x.filename).stem:entry(x,data,0).decode('utf8',errors='replace').strip() for x in entries
             if x.filename.startswith('txt/') and x.filename.endswith('.txt')}
    by=collections.defaultdict(list)
    for x in entries:
        if not x.filename.endswith('_mic1.flac'):continue
        uid=Path(x.filename).stem[:-5]
        if scripts.get(uid) and '\ufffd' not in scripts[uid] and x.file_size>30000:by[uid.split('_')[0]].append((uid,x))
    assert len(by)==109
    names=sorted(by)
    random.Random(2025).shuffle(names)
    def group(i):
        sp=names[i]
        items=by[sp]
        rng=random.Random(stable_seed(2025,sp))
        need=18+int(i<38)
        k=rng.randrange(len(items)-need-4)
        selection=items[k:k+need+4]
        start=selection[0][1].header_offset+CD
        last=selection[-1][1]
        buf=fetch(start,last.header_offset+CD+last.compress_size+512,cache)
        result=[]
        for uid,x in selection:
            blob=entry(x,buf,start)
            if not 1<=sf.info(io.BytesIO(blob)).duration<=20:continue
            result.append(materialize(a.out,'vctk',uid,'VCTK-0.92-mic1',sp,scripts[uid],blob))
            if len(result)==need:break
        assert len(result)==need,sp
        print(sp,len(result),flush=True)
        return result
    with concurrent.futures.ThreadPoolExecutor(a.workers) as pool:rows=sum(pool.map(group,range(len(names))),[])
    assert len(rows)==2000
    return rows
def libri(a):
    group=collections.defaultdict(list)
    names=set()
    for split,sha in TAR.items():
        archive=a.archives/(split+'.tar.gz')
        if not archive.exists():
            archive.parent.mkdir(exist_ok=True,parents=True)
            tmp=archive.with_suffix('.part')
            urllib.request.urlretrieve('https://www.openslr.org/resources/12/'+archive.name,tmp)
            assert digest(tmp)==sha
            tmp.replace(archive)
        assert digest(archive)==sha
        texts={}
        files={}
        with tarfile.open(archive,'r|gz') as tar:
            for x in tar:
                if not x.isfile():continue
                if x.name.endswith('.trans.txt'):
                    for line in tar.extractfile(x).read().decode().splitlines():
                        uid,t=line.split(' ',1)
                        texts[uid]=t
                if x.name.endswith('.flac'):
                    uid=Path(x.name).stem
                    b=tar.extractfile(x).read()
                    dur=sf.info(io.BytesIO(b)).duration
                    if 1.5<=dur<=25:files[uid]=b
        speakers=sorted(set(k.split('-')[0] for k in files))
        if split=='test-other':speakers=[max(speakers,key=lambda s:sum(k.startswith(s+'-') for k in files))]
        assert names.isdisjoint(speakers)
        names.update(speakers)
        for uid in sorted(files):
            sp=uid.split('-')[0]
            if sp in speakers:group[sp].append((uid,split,texts[uid],files[uid]))
        print(split,len(speakers),sum(map(len,group.values())),flush=True)
        del files
    names=sorted(names)
    assert len(names)==41
    random.Random(2025).shuffle(names)
    for sp in names:random.Random(stable_seed(2025,sp)).shuffle(group[sp])
    selected=[]
    while len(selected)<2600:
        assert any(group.values()),'Insufficient complete utterances'
        for sp in names:
            if not group[sp]:continue
            uid,split,text,blob=group[sp].pop()
            selected.append(materialize(a.out,'libri',uid,'LibriSpeech-'+split,sp,text,blob))
            if len(selected)==2600:break
    return selected
def finalize(rows,a,name):
    rng=random.Random(2025)
    rng.shuffle(rows)
    for row in rows:
        g=random.Random(stable_seed(2025,row['id']+':target'))
        while True:
            t=g.choice(rows)
            if t['speaker']!=row['speaker'] and t['ref_text']!=row['ref_text'] and .55<=len(t['ref_text'])/len(row['ref_text'])<=1.8:break
        row.update(target_id=t['id'],target_text=t['ref_text'])
    write_jsonl(a.out/(name+'.jsonl'),rows)
def verify(root):
    summary={}
    allrows=[]
    for name,n,s in [('vctk',2000,109),('libri',2600,41)]:
        path=root/(name+'.jsonl')
        rows=read_jsonl(path)
        info={r['id']:r for r in rows}
        assert len(info)==len(rows)==n and len({r['speaker'] for r in rows})==s
        for r in rows:
            t=info[r['target_id']]
            assert t['ref_text']==r['target_text']!=r['ref_text'] and t['speaker']!=r['speaker']
            assert r['watermark']==bitstring(2025,r['id']) and digest(root/r['audio'])==r['audio_sha256']
        allrows+=rows
        summary[name]=dict(samples=n,speakers=s,sha256=digest(path),corpora=dict(collections.Counter(r['source'] for r in rows)))
    assert len(set(r['id'] for r in allrows))==4600 and len(set(r['speaker'] for r in allrows))==150
    summary.update(samples=4600,speakers=150,seed=2025,author_split=False)
    print(summary)
    dump(root/'manifest.json',summary)
def main():
    p=argparse.ArgumentParser()
    p.add_argument('task',choices=['libri','vctk','verify'])
    p.add_argument('--cache',type=Path,default=Path('scale/cache'))
    p.add_argument('--archives',type=Path,default=Path('scale/cache'))
    p.add_argument('--out',type=Path,default=Path('scale/data'))
    p.add_argument('--workers',type=int,default=4)
    a=p.parse_args()
    if a.task=='verify':verify(a.out)
    else:finalize((vctk if a.task=='vctk' else libri)(a),a,a.task)
if __name__=='__main__':main()
