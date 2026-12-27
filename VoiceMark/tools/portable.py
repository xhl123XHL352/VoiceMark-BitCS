"""Build the optional Windows double-click recovery launcher from locked CPython files."""
from pathlib import Path
import json,subprocess
from tools.restore import ensure,checksum

ROOT=Path(__file__).resolve().parents[1]
BOOT="boot"
CMD="Windows-Restore.cmd"
FILES=("LICENSE.txt","python.exe","python310.dll","python3.dll","python310.zip",
       "vcruntime140.dll","vcruntime140_1.dll","_hashlib.pyd","libcrypto-1_1.dll",
       "_lzma.pyd","_bz2.pyd","_decimal.pyd","unicodedata.pyd","_uuid.pyd")
BATCH=r"""@echo off
setlocal DisableDelayedExpansion
chcp 65001 >nul
if not exist "%~dp0boot\python.exe" (
  echo Please keep the boot folder next to this file.
  pause
  exit /b 1
)
if "%~1"=="" goto choose
"%~dp0boot\python.exe" -I -S -B -X utf8 "%~dp0restore.py" %*
exit /b %errorlevel%
:choose
"%~dp0boot\python.exe" -I -S -B -X utf8 "%~dp0restore.py" --choose
set "RC=%errorlevel%"
echo.
pause
exit /b %RC%
"""
def portable(folder):
    folder=folder.resolve()
    dst=folder/BOOT
    ensure(not dst.exists() and not (folder/CMD).exists(),"启动目录已存在")
    locks={row["path"]:row for row in map(json.loads,(ROOT/"locks/03-cpu.jsonl").read_text(encoding="utf8").splitlines())}
    def write(where,data):
        with where.open("xb") as f:f.write(data)
    dst.mkdir()
    for name in FILES:
        item=locks["runtime/"+name]
        src=ROOT/item["path"]
        ensure(checksum(src)==item["sha256"],"还原工具依赖不一致 "+name)
        write(dst/name,src.read_bytes())
    write(dst/"python310._pth",b"python310.zip\r\n.\r\n")
    write(folder/CMD,BATCH.replace("\n","\r\n").encode("ascii"))
    proc=subprocess.run([str(dst/"python.exe"),"-I","-S","-B","-X","utf8",str(folder/"restore.py"),"--help"],
                        stdout=subprocess.PIPE,stderr=subprocess.PIPE,cwd=folder)
    ensure(proc.returncode==0 and b"--choose" in proc.stdout,"标准库还原环境不可用 "+proc.stderr.decode("utf8","replace"))
    return [dict(path=f.relative_to(folder).as_posix(),bytes=f.stat().st_size,sha256=checksum(f))
            for f in [folder/CMD,*sorted(dst.iterdir())]]
