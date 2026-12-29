@echo off
setlocal
title Hoan Phi - Web Admin - 8765
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=python"
"%PY%" -m cashback.admin_server
if errorlevel 1 pause
endlocal
