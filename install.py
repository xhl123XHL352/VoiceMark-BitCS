"""Connect the course repository to locally downloaded VoiceMark archives.

Windows x64. Uses only the Python 3.10+ standard library. No network or shell calls.
"""
from pathlib import Path
from zipfile import ZipFile, BadZipFile
import argparse
import hashlib
import json
import os
import shutil
import sys
import time

HERE = Path(__file__).resolve().parent
PROJECT = HERE / "VoiceMark"
SOURCE_LOCK = "afe1de6e75f7cffb171d896305de771e91c2c98d944e09dda32ff96be1c5687f"
RESTORE = "d5cf36a05e7dd88e7f02209ead5005c2b5e3727a18e334d97d33ce44841f9188"
FOLDERS = {
    "A_基础运行": (2, 3),
    "B_现场克隆与转写": (6, 7, 8, 11),
    "C_完整试听": (5,),
    "D_语料与对照模型": (4, 9, 10),
    "E_GPU加速": (12,),
}
GROUP = {i: name for name, ids in FOLDERS.items() for i in ids}
LABEL = {"base": "基础水印与检测", "live": "现场克隆和转写", "demo": "现场功能和完整试听",
         "full": "完整实验含 CUDA", "cpu": "完整实验，仅 CPU", "core": "仅核心权重（已有 Python 环境）"}
SOURCE_INFO = {"source_lock_sha256": SOURCE_LOCK, "packs": [{"files": 1519}]}


def require(ok, message):
    if not ok:
        raise ValueError(str(message))


def restore_tools():
    import importlib.util
    helper = PROJECT / "tools/restore.py"
    require(PROJECT.resolve() == PROJECT and helper.resolve().is_relative_to(PROJECT),
            "项目根目录应与安装脚本一同保留。")
    require(hashlib.sha256(helper.read_bytes()).hexdigest() == RESTORE, "还原脚本版本不匹配。")
    spec = importlib.util.spec_from_file_location("vm_restore", helper)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def find_archive(folder, i, item):
    name = item["name"]
    for candidate in (folder/name, folder/GROUP[i]/name):
        if candidate.is_file():
            return candidate
    return None


def selection(restore, kit, gpu):
    if kit == "core":
        require(not gpu, "仅安装权重时不需要 GPU 运行包。")
        return [2]
    source = "full" if kit == "cpu" else kit
    ids = [i for i in restore.KITS[source] if i != 1 and not (kit == "cpu" and i == 12)]
    require(not (gpu and kit == "cpu"), "不能同时选择仅 CPU 和 GPU。")
    if gpu and 12 not in ids:
        ids.append(12)
    return ids


def choose(restore, items, folder):
    print("\nVoiceMark　选择安装内容\n")
    print("读取 ZIP 的位置", folder)
    for n, (kit, title) in enumerate(LABEL.items(), 1):
        ids = selection(restore, kit, False)
        absent = [f"{i:02d}" for i in ids if not find_archive(folder, i, items[i])]
        note = "　未找到 " + "、".join(absent) if absent else "　包齐全"
        size = sum(items[i]["extracted_bytes"] for i in ids)
        print(f" {n}　{title}　展开约 {size/2**30:.2f} GiB{note}")
    print(" 0　退出\n")
    opt = input("输入 1 至 6，按回车默认安装基础版　").strip() or "1"
    if opt == "0":
        return None, False
    require(opt in ("1","2","3","4","5","6"), "选项无效。")
    key = list(LABEL)[int(opt)-1]
    gpu = False
    if key in ("base","live","demo") and find_archive(folder, 12, items[12]):
        gpu = input("同时安装 NVIDIA CUDA 加速包？输入 y 添加，直接回车跳过　").strip().lower() == "y"
    return key, gpu


def check_zip_members(archive, manifest, deep):
    """Match every entry to a trusted manifest before installing anything."""
    missing = set(manifest)
    with ZipFile(archive) as z:
        for member in z.infolist():
            name = member.filename
            require(name == member.orig_filename and name.startswith("VoiceMark/")
                    and member.external_attr >> 28 != 10, "压缩包成员异常 " + name)
            key = name[len("VoiceMark/"):]
            require(key in missing, "清单外的文件或重复文件 " + name)
            missing.remove(key)
            size, expected = manifest[key]
            require(size == member.file_size, "大小不一致 " + key)
            if deep:
                h = hashlib.sha256()
                with z.open(member) as reader:
                    for block in iter(lambda: reader.read(1024*1024), b""):
                        h.update(block)
                require(h.hexdigest() == expected, "压缩包内文件的内容不符 " + key)
    require(not missing, "压缩包缺少文件 " + archive.name)


def complete(restore, manifest):
    """An earlier complete installation can be extended without overwriting it."""
    # No files can pre-exist below a missing first-level directory. Full path
    # and digest checks still run on every member when the ZIP is unpacked.
    parents = {name.partition("/")[0] for name in manifest}
    if parents and all(not os.path.lexists(PROJECT/restore.safe_name(name)) for name in parents):
        return False
    existing = 0
    tick = time.monotonic()
    for i, (name, (size, expected)) in enumerate(manifest.items(), 1):
        if time.monotonic() - tick >= 8:
            print(f"  已核对本地文件 {i-1:,} / {len(manifest):,}", flush=True)
            tick = time.monotonic()
        file = PROJECT / restore.safe_name(name)
        require(file.resolve().is_relative_to(PROJECT) and not file.is_symlink(), "不接受链接或越界路径 " + name)
        if file.exists():
            require(file.is_file() and file.stat().st_size == size and restore.checksum(file) == expected,
                    "已有文件与清单不同，已停止。请在新解压的源码中安装，保留现有数据。涉及文件 " + name)
            existing += 1
    require(existing in (0,len(manifest)), "发现部分安装的包。请在新解压的源码中安装，保留现有目录。")
    return existing == len(manifest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kit",choices=LABEL,default=os.getenv("VM_KIT") or None)
    parser.add_argument("--packages",type=Path,help="含 A 至 E 分组的总目录，也可使用直接存放 ZIP 的目录")
    parser.add_argument("--gpu",action="store_true",help="额外安装 12 包")
    parser.add_argument("--check-only",action="store_true",help="只检查源码和所需 ZIP，不写入项目")
    parser.add_argument("--deep",action="store_true",help="另逐文件读取 ZIP 内容并复算 SHA-256")
    args = parser.parse_args()
    place = os.environ.get("VM_PACKAGES","").strip().strip('"')
    folder = args.packages or (Path(place) if place else HERE/"packages")
    if not args.packages and not place and not folder.is_dir():
        folder = HERE.parent / "VoiceMark_百度网盘"
    folder = folder.resolve()
    require(folder.is_dir(), "没有找到资源目录，请指定网盘 ZIP 下载位置。")
    restore = restore_tools()
    restore.verify_source(PROJECT,SOURCE_INFO)
    items = {int(p["group"][:2]):p for p in json.loads((PROJECT/"locks/packs.json").read_text(encoding="utf-8"))}
    require(set(items) == set(GROUP), "资源清单版本有误。")
    kit = args.kit
    gpu = args.gpu
    if not kit:
        if args.check_only:
            kit = "full"
        else:
            kit, add = choose(restore,items,folder)
            if not kit:
                return
            gpu = gpu or add
    ids = selection(restore,kit,gpu)
    need, archives, seen, missing, total = 0, {}, set(), [], 0
    print("安装组合",LABEL[kit],"　包编号"," ".join(f"{i:02d}" for i in ids),flush=True)
    for i in ids:
        item = items[i]
        print(f"检查 {i:02d}　{item['title']}", flush=True)
        manifest = restore.resource_manifest(PROJECT, item)
        require(seen.isdisjoint(manifest), "发现跨包重复路径。")
        seen.update(manifest)
        if not args.check_only and complete(restore,manifest):
            print("已安装且内容一致，保留",item["title"],flush=True)
            continue
        archive = find_archive(folder, i, item)
        if archive is None:
            missing.append(GROUP[i]+"/"+item["name"])
            continue
        archives[i] = archive
        need += item["extracted_bytes"]
    require(not missing,"请补齐以下压缩包，无需改名或手动解压。\n"+"\n".join(missing))
    if not args.check_only:
        require(shutil.disk_usage(PROJECT).free > need+512*2**20, f"剩余空间不足，请预留至少 {need/2**30+.5:.2f} GiB。")
        restore.path_limit(PROJECT, archives.values())
    for i, archive in archives.items():
        manifest = restore.resource_manifest(PROJECT, items[i])
        print(f"核验 {archive.name}　{items[i]['bytes']/2**30:.2f} GiB", flush=True)
        restore.verify_zip(archive.parent,items[i])
        check_zip_members(archive,manifest,args.deep)
        total += len(manifest)
        print(f"  通过{('逐文件摘要' if args.deep else '清单')}核对，共 {len(manifest):,} 项",flush=True)
    if args.check_only:
        print(f"校验通过。共 {len(archives)} 个包，{total:,} 个资源文件。未安装资源。")
        return
    for i, archive in archives.items():
        print("正在安装",archive.name,flush=True)
        restore.unpack(archive,PROJECT,restore.resource_manifest(PROJECT,items[i]))
    if kit == "core":
        print("核心权重已就绪。在已安装依赖的 Python 环境下执行 python -B check_cpu.py。")
        return
    print("安装完成。请在仓库根目录双击「启动工作台.cmd」，也可运行 VoiceMark 下的「一键实测.cmd」。")


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        raise SystemExit("已停止。")
    except (ValueError,OSError,KeyError,BadZipFile) as exc:
        raise SystemExit("没有完成　"+str(exc))
