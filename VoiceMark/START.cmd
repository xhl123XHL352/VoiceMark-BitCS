@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
chcp 65001 >nul
if exist "runtime\python.exe" (
  "runtime\python.exe" -B -X utf8 -u run.py serve --open %*
) else if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -B -X utf8 -u run.py serve --open %*
) else (
  python -B -X utf8 -u run.py serve --open %*
)
if errorlevel 1 pause
