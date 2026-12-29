@echo off
setlocal
title Hoan Phi - Telegram LIVE
cd /d "%~dp0"
set "APP_MODE=live"
set "PYTHONUTF8=1"
set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=python"
echo Telegram LIVE 0.35 - Web admin login via /admin
"%PY%" -m cashback.bot
if errorlevel 1 pause
endlocal
