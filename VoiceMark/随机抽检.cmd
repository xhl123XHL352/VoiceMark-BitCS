@echo off
setlocal
cd /d "%~dp0" || exit /b 1
set "PYTHONUTF8=1"
chcp 65001 >nul
if exist "runtime\python.exe" (
  "runtime\python.exe" -B -X utf8 -u client\spotcheck.py %*
) else if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -B -X utf8 -u client\spotcheck.py %*
) else (
  python -B -X utf8 -u client\spotcheck.py %*
)
set "rc=%ERRORLEVEL%"
if not "%rc%"=="0" echo Check failed. Exit code %rc%.
pause
exit /B %rc%
