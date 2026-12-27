@echo off
setlocal EnableExtensions DisableDelayedExpansion
set "PSModulePath=%SystemRoot%\System32\WindowsPowerShell\v1.0\Modules"
chcp 65001 >nul
cd /d "%~dp0" || exit /b 1
set "VM_PACKAGES=%~1"
set "VM_KIT=%~2"
set "VM_CPU=VoiceMark-03-cpu.zip"
if defined VM_PACKAGES goto found
if exist "packages\%VM_CPU%" set "VM_PACKAGES=%CD%\packages"
if exist "packages\A_基础运行\%VM_CPU%" set "VM_PACKAGES=%CD%\packages"
if defined VM_PACKAGES goto found
if exist "..\VoiceMark_百度网盘\A_基础运行\%VM_CPU%" set "VM_PACKAGES=%CD%\..\VoiceMark_百度网盘"
if exist "..\VoiceMark_百度网盘\%VM_CPU%" set "VM_PACKAGES=%CD%\..\VoiceMark_百度网盘"
if defined VM_PACKAGES goto found
echo 请粘贴资源总目录的路径。保留下载的 ZIP，无需手工解压。
set /p "VM_PACKAGES=资源目录  "
if not defined VM_PACKAGES exit /b 0

:found
echo 正在从 03 包核对并加载便携启动环境，请稍候。
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoLogo -NoProfile -NonInteractive -Command ^
  "$ErrorActionPreference='Stop'; $base=$env:VM_PACKAGES.Trim().Trim([char]34); $cpu=$env:VM_CPU;" ^
  "$file=Join-Path $base $cpu; if (!(Test-Path -LiteralPath $file -PathType Leaf)) {$file=Join-Path (Join-Path $base 'A_基础运行') $cpu};" ^
  "if (!(Test-Path -LiteralPath $file -PathType Leaf)) {throw ('缺少基础运行包 '+$cpu+'。请选择 A 组的上级目录，或放有 ZIP 的目录。')};" ^
  "if ((Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash -ne '7da295603193e206525009d95d33f0cb5af12e72ea4f950789e45a4a55ee3cdf') {throw '03 包不完整或版本不符，请重新下载。'};" ^
  "Add-Type -AssemblyName System.IO.Compression.FileSystem; $out=[IO.Directory]::CreateDirectory((Join-Path $PWD.Path '.vm-boot'));" ^
  "if ($out.Attributes -band [IO.FileAttributes]::ReparsePoint) {throw '不能使用链接目录作为启动缓存。'};" ^
  "$z=[IO.Compression.ZipFile]::OpenRead((Get-Item -LiteralPath $file).FullName);" ^
  "try {foreach($n in ('python.exe','python3.dll','python310.dll','python310.zip','python310._pth','vcruntime140.dll','vcruntime140_1.dll','_hashlib.pyd','libcrypto-1_1.dll','_lzma.pyd','_bz2.pyd','_decimal.pyd','unicodedata.pyd','_uuid.pyd','LICENSE.txt')) {" ^
  "$e=$z.GetEntry('VoiceMark/runtime/'+$n); $p=Join-Path $out.FullName $n; if (!(Test-Path -LiteralPath $p)) {[IO.Compression.ZipFileExtensions]::ExtractToFile($e,$p,$false)};" ^
  "$s=$e.Open(); try {if ((Get-FileHash -InputStream $s -Algorithm SHA256).Hash -ne (Get-FileHash -LiteralPath $p -Algorithm SHA256).Hash) {throw ('启动缓存不同，请重新解压源码。'+$n)}} finally {$s.Dispose()}" ^
  "}} finally {$z.Dispose()}"
if errorlevel 1 goto failed
".vm-boot\python.exe" -I -S -B -X utf8 -u install.py
if errorlevel 1 goto failed
if not defined VM_KIT pause
exit /b 0

:failed
echo 资源尚未安装完成。请检查文件名、下载目录和上面的错误提示。
if not defined VM_KIT pause
exit /b 1
