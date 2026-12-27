"""Download and verify the two independent LibriSpeech splits and Mandarin FLEURS."""
import argparse,hashlib,urllib.request,time,concurrent.futures
from pathlib import Path
from urllib.parse import urlparse

FLEURS="70bb2e84b976b7e960aa89f1c648e09c59f894dd"
def mirrors(name):
    return [f"https://{host}/resources/12/{name}.tar.gz" for host in
            ["openslr.magicdatatech.com","www.openslr.org","openslr.elda.org","openslr.trmal.net"]]
def fleurs(name):
    return [f"https://{host}/datasets/google/fleurs/resolve/{FLEURS}/data/cmn_hans_cn/{name}"
            for host in ("huggingface.co","hf-mirror.com")]

FILES={
 "dev-clean.tar.gz":(mirrors("dev-clean"),"76f87d090650617fca0cac8f88b9416e0ebf80350acb97b343a85fa903728ab3"),
 "dev-other.tar.gz":(mirrors("dev-other"),"12661c48e8c3fe1de2c1caa4c3e135193bfb1811584f11f569dd12645aa84365"),
 "mandarin.tar.gz":(fleurs("audio/test.tar.gz"),"09d19ad18f5d7e91076880807e866cd16abd924c7052b55f71cdae91714fc166"),
 "mandarin.tsv":(fleurs("test.tsv"),"3c520b03f63be24c7096021605a95a351038d541")
}
def valid(p,expected):
    if not p.is_file():return False
    if len(expected)==40:
        return hashlib.sha1(f"blob {p.stat().st_size}\0".encode()+p.read_bytes()).hexdigest()==expected
    h=hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda:f.read(1024*1024),b""):h.update(b)
    return h.hexdigest()==expected
def fetch(root,name):
    urls,check=FILES[name]
    final=root/name
    if valid(final,check):return
    partial=root/(name+".part")
    for i in range(8):
        offset=partial.stat().st_size if partial.is_file() else 0
        url=urls[i%len(urls)]
        try:
            with urllib.request.urlopen(urllib.request.Request(url,headers={"Range":f"bytes={offset}-"}),timeout=70) as req:
                if req.status==206:
                    if not req.headers.get("Content-Range","").startswith(f"bytes {offset}-"):raise ValueError("Unexpected range")
                elif req.status==200:offset=0
                else:raise OSError("HTTP "+str(req.status))
                print(name,urlparse(req.url).hostname,req.status,offset,flush=True)
                with partial.open("ab" if offset else "wb") as f:
                    for b in iter(lambda:req.read(2**18),b""):
                        f.write(b)
                        if f.tell()>540000000:raise ValueError("Over size limit")
                        if f.tell()%(2**25)<len(b):print(name,f.tell(),flush=True)
            if valid(partial,check):
                partial.replace(final)
                print("OK",name,flush=True)
                return
            if not req.headers.get("Content-Range","").endswith("/"+str(partial.stat().st_size)):
                continue
            partial.rename(partial.with_suffix(".bad"+str(time.time_ns())))
        except Exception as e:
            print(name,i,str(e)[:120],flush=True)
        time.sleep(1+i)
    raise RuntimeError("Cannot fetch "+name)
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("cache",type=Path)
    a=p.parse_args()
    a.cache.mkdir(exist_ok=True,parents=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        jobs=[pool.submit(fetch,a.cache,n) for n in FILES]
        for j in jobs:j.result()
if __name__=="__main__":main()
