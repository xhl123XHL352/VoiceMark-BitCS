"""Prepare a fixed, small VCTK 0.92 evaluation subset from byte ranges of a pinned Parquet shard."""
import argparse, random, json, re, struct, io, urllib.request, time
from pathlib import Path
from collections import Counter,defaultdict
import pyarrow.parquet as pq
import soundfile as sf
from vmkit.common import stable_seed,digest,write_jsonl,dump
from vmkit.data import bitstring
REV='0492fa00cf72afb16e753e95d0ec3439eebb07a6'
URL='https://huggingface.co/datasets/thelarryproject/vctk/resolve/'+REV+'/train/train-00000-of-00022.parquet?download=true'
class Parts(io.RawIOBase):
    def __init__(self,parts):self.parts=parts;self.n=510002388;self.pos=0
    def readable(self):return True
    def seekable(self):return True
    def seek(self,off,whence=0):
        self.pos=[0,self.pos,self.n][whence]+off
        assert 0<=self.pos<=self.n
        return self.pos
    def tell(self):return self.pos
    def read(self,n=-1):
        if n<0:n=self.n-self.pos
        for off,buf in self.parts:
            at=self.pos-off
            if at>=0 and at+n<=len(buf):
                self.pos+=n
                return buf[at:at+n]
        raise IOError('Requested unavailable range')
def get(cache,name,off,num,check):
    path=cache/name
    if not path.exists() or path.stat().st_size<num:
        for i in range(4):
            try:
                request=urllib.request.Request(URL,headers={'Range':f'bytes={off}-{off+num-1}'})
                with urllib.request.urlopen(request,timeout=180) as response:
                    if response.status!=206:raise IOError('Range downloads required')
                    data=response.read(num)
                if len(data)!=num:raise IOError('Truncated')
                path.write_bytes(data)
                break
            except Exception:
                if i==3:raise
                time.sleep(3)
    data=path.read_bytes()[:num]
    if name in check:assert hashlib.sha256(data).hexdigest()==check[name]
    return off,data
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--cache',type=Path,default=Path('data/vctk_parts'))
    ap.add_argument('--out',type=Path,default=Path('data/vctk'))
    args=ap.parse_args()
    args.cache.mkdir(exist_ok=True,parents=True);args.out.mkdir(exist_ok=True,parents=True)
    lock=Path(__file__).with_name('configs')/'vctk.lock.json'
    check=json.loads(lock.read_text()) if lock.exists() else {}
    chunks=[('vctk_tail.bin',508953812,1048576),('vctk0.parquet.part',0,8388608)]+[('vctk_g%d.bin'%(i+1),off,2097152)for i,off in enumerate([102045878,209206473,305297056,399733455,499375594])]
    parts=[get(args.cache,*spec,check) for spec in chunks]
    f=pq.ParquetFile(Parts(parts))
    samples=defaultdict(list)
    for i,(start,raw) in enumerate(parts[1:]):
        group=f.metadata.row_group(i)
        assert group.column(0).dictionary_page_offset==(4 if i==0 else start)
        rows=f.read_row_group(i,columns=['id','speaker_id','mic_id','text_original'],use_threads=False).to_pylist()
        # Uncompressed PLAIN FLAC byte arrays in this exact revision. Only complete files at the start of a row group.
        offset=group.column(5).data_page_offset-start
        assert group.column(5).compression=='UNCOMPRESSED' and not group.column(5).has_dictionary_page
        markers=[m.start() for m in re.finditer(b'fLaC',raw) if m.start()>=offset]
        for row,at in zip(rows,markers):
            length=struct.unpack_from('<I',raw,at-4)[0]
            if at+length>len(raw):break
            blob=raw[at:at+length]
            pcm,sr=sf.read(io.BytesIO(blob))
            assert sr==48000 and pcm.ndim==1 and len(pcm)==sf.info(io.BytesIO(blob)).frames
            if row['mic_id']!='mic1' or len(pcm)<sr*1.5 or len(pcm)>sr*10:continue
            uid=row['id'];sp=row['speaker_id'];assert uid.split('_')[0]==sp and re.fullmatch(r'p\d+_\d+',uid)
            path=args.out/(uid+'.flac');path.write_bytes(blob)
            samples[sp].append(dict(id=uid,audio=str(path.resolve()),watermark=bitstring(2025,uid),source='VCTK-0.92-mic1-subset',
                speaker=sp,duration=len(pcm)/sr,ref_text=row['text_original'].strip(),offset=at+start,flac_sha256=digest(path)))
    for v in samples.values():random.Random(2025).shuffle(v)
    print({k:len(v)for k,v in samples.items()})
    test=[];support=[]
    for k,v in sorted(samples.items()):
        assert len(v)>=2
        test.extend(v[:2]);support.extend(v[2:])
    for r in test:
        target=random.Random(stable_seed(2025,r['id']+':target')).choice([s for s in test if s['speaker']!=r['speaker'] and r['ref_text']!=s['ref_text']])
        r.update(target_id=target['id'],target_text=target['ref_text'])
    assert not set(r['id'] for r in test)&set(r['id'] for r in support)
    write_jsonl(args.out/'test.jsonl',test)
    write_jsonl(args.out/'support.jsonl',support)
    print('test',len(test),'support',len(support))
    if not check:dump(lock,{spec[0]:hashlib.sha256(raw).hexdigest() for spec,(_,raw) in zip(chunks,parts)})
if __name__=='__main__':
    import hashlib
    main()
