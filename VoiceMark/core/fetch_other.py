"""Fetch checked byte ranges, resume, and verify models against pinned HF metadata."""
import argparse, json, urllib.request, concurrent.futures, time, hashlib, shutil, os
from pathlib import Path
from vmkit.common import digest
lock=json.loads((Path(__file__).parent/'configs/other.lock.json').read_text())
def valid(p,v):
    if not p.is_file() or p.stat().st_size!=v['size']:return False
    if 'lfs' in v:return digest(p)==v['lfs']['sha256']
    return hashlib.sha1(('blob %d\0'%v['size']).encode()+p.read_bytes()).hexdigest()==v['blobId']
def verify(root,name):
    for v in lock[name]['files']:
        if not valid(root/v['rfilename'],v):raise ValueError('model missing or corrupt '+v['rfilename'])
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('model',choices=['cosy','mask','w2v'])
    ap.add_argument('folder',type=Path)
    ap.add_argument('--workers',type=int,default=4)
    args=ap.parse_args()
    config=lock[args.model]
    for v in sorted(config['files'],key=lambda r:r['size']):
        name=v['rfilename']
        dest=args.folder/name
        if valid(dest,v):continue
        folder=dest.parent/(dest.name+'.parts')
        folder.mkdir(exist_ok=True,parents=True)
        size=v['size']
        url=os.environ.get('HF_ENDPOINT','https://huggingface.co')+'/'+config['repo']+'/resolve/'+config['revision']+'/'+name+'?download=true'
        def download(i):
            path=folder/str(i)
            length=min(4*1024*1024,size-i)
            if path.is_file() and path.stat().st_size==length:return path
            for attempt in range(24):
                try:
                    have=path.stat().st_size if path.exists() else 0
                    if have==length:return path
                    if have>length:path.unlink();continue
                    start=i+have
                    req=urllib.request.Request(url,headers={'Range':f'bytes={start}-{i+length-1}','User-Agent':'VoiceMark-Research/1.0'})
                    with urllib.request.urlopen(req,timeout=50) as stream:
                        if stream.status==206:
                            assert stream.headers.get('Content-Range','').startswith(f'bytes {start}-')
                        elif start or length!=size:raise ValueError('Server ignored Range')
                        with path.open('ab') as out:
                            while b:=stream.read(65536):out.write(b)
                    if path.stat().st_size==length:return path
                except Exception as e:
                    if path.is_file() and path.stat().st_size==length:return path
                    if attempt in (1,5,9):print(name,i,type(e).__name__,str(e)[:110],flush=True)
                    time.sleep(min(attempt+1,6))
            raise IOError('Retry to resume '+name)
        print('fetching',name,flush=True)
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
            parts=list(pool.map(download,range(0,size,4*1024*1024)))
        tmp=dest.with_suffix(dest.suffix+'.assembling')
        with tmp.open('wb') as out:
            for p in parts:
                with p.open('rb') as src:shutil.copyfileobj(src,out)
        if not valid(tmp,v):raise IOError('Bad digest for '+name)
        tmp.replace(dest)
        for p in parts:p.unlink()
        folder.rmdir()
        print('verified',name,flush=True)
    verify(args.folder,args.model)
if __name__=='__main__':main()
