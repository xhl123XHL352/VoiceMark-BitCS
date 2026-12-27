"""Build a local source zip, Git bundle and volume index after sealing and committing."""
import argparse,hashlib,json,shutil,sys,zipfile,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.seal import staged,material,git,TARGET
from tools.restore import ensure,checksum
from tools.portable import portable,CMD,BOOT

def write(path,b):
    with path.open("xb") as f:f.write(b)

def check_source_zip(path,listing):
    files={r["path"]:r for r in listing}
    lock=TARGET.relative_to(ROOT).as_posix()
    files[lock]=dict(bytes=TARGET.stat().st_size,sha256=checksum(TARGET))
    n=len(files)
    size=0
    with zipfile.ZipFile(path) as z:
        for item in z.infolist():
            if item.is_dir():continue
            ensure(item.filename.startswith("VoiceMark/"),item.filename)
            name=item.filename.removeprefix("VoiceMark/")
            row=files.pop(name)
            ensure(row["bytes"]==item.file_size and row["sha256"]==hashlib.sha256(z.read(item)).hexdigest(),name)
            size+=item.file_size
    ensure(not files,"Missing files in Git archive")
    return dict(id=1,group="01-source",name=path.name,title="源码、示例和实验结果索引",files=n,
                sha256=checksum(path),bytes=path.stat().st_size,extracted_bytes=size)

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--folder",type=Path,required=True,help="Directory containing the verified resource ZIPs")
    ap.add_argument("--bundle",type=Path,required=True,help="New local .bundle file")
    args=ap.parse_args()
    folder=args.folder.resolve()
    bundle=args.bundle.resolve()
    target=folder/"VoiceMark-01-source.zip"
    extra=[folder/f for f in ("index.json","restore.py","SHA256SUMS.txt")]
    ensure(not any(p.exists() for p in (target,bundle,folder/CMD,folder/BOOT,*extra)),"Existing source release, use a separate destination")
    ensure(not git("rev-parse","--show-prefix").strip(),"Standalone offline archiving requires a separate workbench-only Git repository. Use git archive at the top level for course releases.")
    ensure(not git("status","--porcelain=v1","-z"),"Commit the reviewed release first")
    ensure(not git("remote"),"Expected the local-only project")
    listing=staged()
    ensure(material(listing)==TARGET.read_bytes() and git("show","HEAD:locks/source.jsonl")==TARGET.read_bytes(),"Changed source inventory")
    revision=git("rev-parse","HEAD").decode().strip()
    resources=json.loads((ROOT/"locks/packs.json").read_text(encoding="utf8"))
    for i,r in enumerate(resources,2):
        p=folder/r["name"]
        ensure(int(r["group"][:2])==i and p.stat().st_size==r["bytes"] and checksum(p)==r["sha256"],p)
        print("Verified",p.name,flush=True)
    ensure(len(resources)==11,"Expected eleven resource packages")
    git("fsck","--full")
    git("archive","--format=zip","--prefix=VoiceMark/","--output="+str(target),revision)
    info=check_source_zip(target,listing)
    git("bundle","create",str(bundle),"--all")
    git("bundle","verify",str(bundle))
    packs=[info]+[dict(id=i,**r) for i,r in enumerate(resources,2)]
    data=dict(schema=1,commit=revision,source_lock_sha256=checksum(TARGET),
              git_bundle=dict(name=bundle.name,sha256=checksum(bundle),bytes=bundle.stat().st_size),packs=packs)
    write(extra[1],(ROOT/"tools/restore.py").read_bytes())
    data["windows_launcher"]=portable(folder)
    write(extra[0],(json.dumps(data,ensure_ascii=False,indent=2)+"\n").encode("utf8"))
    hashes=[r["sha256"]+"  "+r["name"] for r in packs]+[checksum(p)+"  "+p.name for p in extra[:2]]
    hashes.extend(v["sha256"]+"  "+v["path"] for v in data["windows_launcher"])
    write(extra[2],("\n".join(hashes)+"\n").encode("ascii"))
    print("Revision",revision,"ZIPs",len(packs),"bytes",sum(i["bytes"] for i in packs))
    print("Git bundle",data["git_bundle"])

if __name__=="__main__":main()
