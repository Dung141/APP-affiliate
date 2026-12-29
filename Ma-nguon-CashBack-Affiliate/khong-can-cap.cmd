@echo off
setlocal
title Hoan Phi - Dung app khong can cap
cd /d "%~dp0" || exit /b 1
chcp 65001 >nul
set "PYTHONUTF8=1"
set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" (
    echo Run setup-api.cmd first.
    pause
    exit /b 1
)
rem No argument: only say whether the cable-free path is ready. on / off: open or close it.
set "ACTION=%~1"
if not defined ACTION set "ACTION=check"
"%PY%" -X utf8 -m cashback.private_network %ACTION%
pause
