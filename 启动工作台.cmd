@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0" || exit /b 1
chcp 65001 >nul
set "PYTHONUTF8=1"
set "PYTHON=python"
if exist ".live\Scripts\python.exe" set "PYTHON=.live\Scripts\python.exe"
if exist ".venv\Scripts\python.exe" set "PYTHON=.venv\Scripts\python.exe"
if exist "VoiceMark\.venv\Scripts\python.exe" set "PYTHON=VoiceMark\.venv\Scripts\python.exe"
if exist "VoiceMark\runtime\python.exe" set "PYTHON=VoiceMark\runtime\python.exe"
"%PYTHON%" -B -X utf8 -u VoiceMark\run.py serve --open %*
set "rc=%errorlevel%"
if not "%rc%"=="0" (
  echo 启动未完成。请按 README 检查运行环境、权重和端口。
  if not defined VM_NO_PAUSE pause
)
exit /b %rc%
