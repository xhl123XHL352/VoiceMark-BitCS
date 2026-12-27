"""Restore only verified local VoiceMark packages. Standard Python >=3.10, no internet."""
from pathlib import Path,PurePosixPath
from zipfile import ZipFile
import os,sys,shutil,hashlib,json,argparse,time
HERE=Path(__file__).resolve().parent
KITS={"base":[1,2,3],"live":[1,2,3,6,7,8,11],"demo":[1,2,3,5,6,7,8,11],"full":list(range(1,13))}

def ensure(ok,why):
    if not ok:raise ValueError(str(why))

def checksum(path):
    # Avoid allocating a megabyte for each small JSON or audio clip on Windows.
    path=Path(path)
    if path.stat().st_size<=2**20:return hashlib.sha256(path.read_bytes()).hexdigest()
    h=hashlib.sha256()
    buf=bytearray(2**20)
    view=memoryview(buf)
    with path.open("rb") as f:
        while n:=f.readinto(buf):h.update(view[:n])
    return h.hexdigest()

def safe_name(k):
    parts=PurePosixPath(k).parts
    ensure(parts and not PurePosixPath(k).is_absolute() and ":" not in k and "\\" not in k and not {p.casefold() for p in parts}.intersection({"..",".git"}),
           "不接受此路径 "+k)
    reserved=getattr(os.path,"isreserved",lambda v:Path(v).is_reserved())
    ensure(not any(v.endswith((" ",".")) or reserved(v) for v in parts),k)
    return Path(*parts)

def read_manifest(folder):
    obj=json.loads((folder/"index.json").read_text(encoding="utf8"))
    ensure(obj["schema"]==1,"请使用同一版本的离线索引和压缩包")
    items={e["id"]:e for e in obj["packs"]}
    ensure(len(items)==len(obj["packs"])==12 and sorted(items)==KITS["full"],"归档索引缺失或重复")
    ensure(obj["packs"][0]["id"]==1,"请使用匹配的源码包与索引")
    return obj,items

def verify_source(folder,obj):
    """Check the actual Git working files too, without requiring a Git executable."""
    inventory=folder/"locks/source.jsonl"
    ensure(checksum(inventory)==obj["source_lock_sha256"],"源码清单和离线包版本不同")
    seen=set()
    for line in inventory.read_text(encoding="utf8").splitlines():
        row=json.loads(line)
        rel=safe_name(row["path"])
        path=folder/rel
        key=rel.as_posix().casefold()
        ensure(key not in seen and path.resolve().is_relative_to(folder) and not path.is_symlink(),rel)
        seen.add(key)
        ensure(path.is_file() and path.stat().st_size==row["bytes"] and checksum(path)==row["sha256"],
               "工作树文件不同，请用新目录恢复 "+str(rel))
    ensure(len(seen)+1==obj["packs"][0]["files"],"源码清单文件数不符")
    print(f"已核对 {len(seen):,} 个源码、样例和索引文件",flush=True)

def verify_zip(folder,item):
    name=item["name"]
    file=folder/safe_name(name)
    ensure(file.is_file(),f"本机缺少 {name}")
    ensure(file.stat().st_size==item["bytes"] and checksum(file)==item["sha256"],"ZIP 校验失败 "+name)
    print("已核对",name,flush=True)
    return file

def resource_manifest(dest,item):
    path=dest/"locks"/safe_name(item["group"]+".jsonl")
    ensure(path.resolve().is_relative_to(dest) and checksum(path)==item["manifest_sha256"],"资源清单版本不同")
    rows={}
    n=0
    with path.open("r",encoding="utf8") as table:
        for line in table:
            r=json.loads(line)
            ensure(r["path"] not in rows,"资源重复 "+r["path"])
            rows[r["path"]]=(r["bytes"],r["sha256"])
            n+=r["bytes"]
    ensure(len(rows)==item["files"] and n==item["extracted_bytes"],"资源清单数量或大小不同")
    return rows

def path_limit(dest,sources):
    if os.name!="nt" or len(str(dest).encode("utf-16le"))//2<95:return
    longest=0
    for src in sources:
        with ZipFile(src) as z:
            longest=max(longest,max(len(f.filename.removeprefix("VoiceMark/").encode("utf-16le"))//2
                                    for f in z.infolist()))
    allowance=258-longest
    if len(str(dest).encode("utf-16le"))//2<=allowance:return
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,r"SYSTEM\CurrentControlSet\Control\FileSystem") as k:
            enabled=winreg.QueryValueEx(k,"LongPathsEnabled")[0]
    except (OSError,ImportError):enabled=None
    message=f"所选包中最长相对路径为 {longest} 个字符。建议将目标路径缩短至 {allowance} 个字符以内。"
    if enabled==0:raise ValueError("当前 Windows 未开启长路径。"+message)
    print(message,flush=True)

def unpack(source,target,expected=None):
    files=0
    written=0
    total=len(expected) if expected is not None else None
    since=time.monotonic()
    with ZipFile(source) as z:
        for member in z.infolist():
            ensure(member.orig_filename==member.filename,"归档名称不一致")
            relative=safe_name(member.filename)
            ensure(relative.parts[0]=="VoiceMark",member.filename)
            if member.is_dir():continue
            ensure(len(relative.parts)>1 and member.external_attr>>28!=10,"异常归档成员")
            p=target.joinpath(*relative.parts[1:])
            ensure(p.resolve().is_relative_to(target),"目录越界")
            if expected is not None:
                key="/".join(relative.parts[1:])
                ensure(key in expected,"清单中缺少文件 "+key)
                size,h=expected.pop(key)
                ensure(size==member.file_size,"文件大小不符 "+key)
            p.parent.mkdir(exist_ok=True,parents=True)
            digest=hashlib.sha256()
            with z.open(member) as src,p.open("xb") as dst:
                for chunk in iter(lambda:src.read(2**20),b""):
                    digest.update(chunk)
                    dst.write(chunk)
                    written+=len(chunk)
                    now=time.monotonic()
                    if now-since>=8:
                        count=f"{files:,} / {total:,}" if total is not None else f"{files:,}"
                        print(f"  已还原 {count} 个文件，写入 {written/2**30:.2f} GiB",flush=True)
                        since=now
            ensure(p.stat().st_size==member.file_size,p.name)
            if expected is not None:ensure(digest.hexdigest()==h,"内容校验未通过 "+key)
            files+=1
    ensure(not expected,"部分文件未还原")
    print(f"已还原 {files:,} 个文件",flush=True)

def choose(folder,items):
    menus=(("base","基础写入与检测"),("live","现场克隆与语音核对"),("demo","全部现场功能和录音回放"),
           ("full","完整实验环境，包含 CUDA"))
    print("VoiceMark　Windows x64 离线还原\n")
    for i,(kit,label) in enumerate(menus,1):
        need=sum(items[k]["extracted_bytes"] for k in KITS[kit])
        missing=[str(k).zfill(2) for k in KITS[kit] if not (folder/safe_name(items[k]["name"])).is_file()]
        lack=("，缺 "+"/".join(missing)+" 包") if missing else ""
        print(f"  {i}　{label}　约 {need/2**30:.2f} GiB{lack}")
    print("  0　退出\n")
    option=input("输入选项 1 至 4，直接回车退出　").strip()
    if option in ("","0"):return None
    ensure(option in ("1","2","3","4"),"选项无效。")
    kit=menus[int(option)-1][0]
    default=folder.parent/("VoiceMark-"+kit)
    i=2
    while default.exists():
        default=folder.parent/("VoiceMark-"+kit+"-"+str(i))
        i+=1
    print("新目录默认放在",default)
    where=input("按回车开始，或输入其他新目录。输入 0 退出　").strip()
    if where=="0":return None
    return kit,(Path(where.strip('"')) if where else default)

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--packages",type=Path,default=HERE)
    ap.add_argument("--choose",action="store_true",help="进入本地还原菜单")
    ap.add_argument("--dest",type=Path,help="全新的项目目录，允许中文和空格")
    ap.add_argument("--kit",choices=KITS,default="full")
    ap.add_argument("--gpu",action="store_true",help="给 base、live 或 demo 增加 CUDA 包")
    ap.add_argument("--check-only",action="store_true")
    ap.add_argument("--clone",action="store_true",help="将资源补到刚从同一提交克隆的空白源码仓库")
    ap.add_argument("--omit-cuda",action="store_true")
    a=ap.parse_args()
    location=a.packages.resolve()
    obj,items=read_manifest(location)
    if a.choose:
        if a.dest or a.clone or a.check_only or a.gpu or a.omit_cuda:ap.error("单独使用 --choose 打开菜单")
        selection=choose(location,items)
        if selection is None:return
        a.kit,a.dest=selection
    ids=KITS[a.kit].copy()
    if a.gpu and 12 not in ids:ids.append(12)
    if a.omit_cuda and 12 in ids:ids.remove(12)
    if a.clone:ids.remove(1)
    if not a.check_only:
        if a.dest is None:ap.error("请指定 --dest 全新目录")
        dest=a.dest.resolve()
        if a.clone:
            ensure((dest/".git").is_dir() and (dest/"locks/source.jsonl").is_file(),"需要同版本 Git 工作树")
            verify_source(dest,obj)
            for i in ids:
                for name in resource_manifest(dest,items[i]):
                    item=dest/safe_name(name)
                    ensure(not item.exists(),"已有文件，请勿覆盖 "+str(item))
        else:ensure(not dest.exists(),"目标目录已存在，请换一个未使用的路径。")
        need=sum(items[i]["extracted_bytes"] for i in ids)
        dest.parent.mkdir(exist_ok=True,parents=True)
        ensure(shutil.disk_usage(dest.parent).free>need+512*1024**2,f"空间不足，至少需要 {need/2**30:.1f} GiB 加临时空间")
    sources={i:verify_zip(location,items[i]) for i in ids}
    if a.check_only:return
    path_limit(dest,sources.values())
    if not a.clone:dest.mkdir()
    for i,f in sources.items():
        print("正在解压",f.name,flush=True)
        expected=None if i==1 else resource_manifest(dest,items[i])
        unpack(f,dest,expected)
        if i==1:verify_source(dest,obj)
    print("完成。请从此目录打开 START.cmd",dest)
if __name__=="__main__":
    try:main()
    except (EOFError,KeyboardInterrupt):raise SystemExit("已停止还原。")
    except (ValueError,OSError,KeyError) as e:raise SystemExit("还原未完成　"+str(e))
