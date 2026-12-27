@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
chcp 65001 >nul
if exist "runtime\python.exe" (
 "runtime\python.exe" -B -X utf8 -u run.py verify
) else if exist ".venv\Scripts\python.exe" (
 ".venv\Scripts\python.exe" -B -X utf8 -u run.py verify
) else (
 python -B -X utf8 -u run.py verify
)
set "rc=%ERRORLEVEL%"
if not "%rc%"=="0" echo Check failed. Exit code %rc%.
if "%rc%"=="0" echo Check passed.
pause
exit /B %rc%
