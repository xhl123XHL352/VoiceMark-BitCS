"""Create the local source inventory from a deliberately staged Git tree.

All experimental inputs, weights, generated WAVs and runtime trees are already
listed separately under locks/. No pushing, staging or changes to Git settings.
"""
import argparse,hashlib,json,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.restore import safe_name,checksum,ensure
TARGET=ROOT/"locks/source.jsonl"

def git(*args):
    return subprocess.check_output(["git",*args],cwd=ROOT)

def staged():
    # Read Git index records using NUL delimiters, including non-ASCII paths.
    rows=[]
    seen=set()
    for line in git("ls-files","--stage","-z").split(b"\0"):
        if not line:continue
        attr,key=line.split(b"\t",1)
        mode,oid,stage=attr.split()
        name=key.decode("utf8")
        if name=="locks/source.jsonl":continue
        ensure(stage==b"0" and mode in (b"100644",b"100755"),"Unexpected staged entry "+name)
        ensure(name.casefold() not in seen,name)
        seen.add(name.casefold())
        p=ROOT/safe_name(name)
        ensure(p.resolve().is_relative_to(ROOT) and not p.is_symlink(),name)
        ensure(p.is_file() and p.stat().st_size<99*1024**2,name)
        ensure(not set(name.split("/")).intersection(("records","dataset","accelerator","runtime","labpack",".env","__pycache__")),name)
        b=p.read_bytes()
        algo="sha1" if len(oid)==40 else "sha256"
        h=hashlib.new(algo,b"blob "+str(len(b)).encode()+b"\0")
        h.update(b)
        ensure(h.hexdigest()==oid.decode(),"Unstaged change or line ending conversion "+name)
        rows.append(dict(path=name,bytes=len(b),sha256=hashlib.sha256(b).hexdigest()))
    ensure(rows,"Empty source inventory")
    return rows

def material(rows):
    return "".join(json.dumps(r,ensure_ascii=False,separators=(",",":"))+"\n" for r in rows).encode("utf-8")

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--write",action="store_true",help="Regenerate only locks/source.jsonl")
    a=ap.parse_args()
    rows=staged()
    if a.write:
        data=material(rows)
        tmp=TARGET.with_suffix(".part")
        with tmp.open("xb") as f:f.write(data)
        tmp.replace(TARGET)
    ensure(TARGET.is_file() and TARGET.read_bytes()==material(rows),"Review, stage the changes, then pass --write.")
    print("Source entries",len(rows),"total bytes",sum(x["bytes"] for x in rows),"inventory SHA-256",checksum(TARGET))

if __name__=="__main__":main()
