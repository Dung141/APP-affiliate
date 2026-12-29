@echo off
setlocal
title Hoan Phi - Android USB - 8443
cd /d "%~dp0" || exit /b 1
set "PYTHONUTF8=1"
set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" goto setup
"%PY%" -c "import cryptography,fastapi,httpx,uvicorn" >nul 2>&1
if errorlevel 1 goto setup
"%PY%" -c "import httpx; httpx.Client().close()" >nul 2>&1
if errorlevel 1 (
    echo Checking HTTP proxy support for Firebase...
    "%PY%" -m pip install --disable-pip-version-check --retries 1 "socksio>=1.0,<2"
    if errorlevel 1 goto setup
    "%PY%" -c "import httpx; httpx.Client().close()"
    if errorlevel 1 goto setup
)
if not exist "data\usb\usb-cert.pem" (
    "%PY%" -m cashback.pair_api --prepare
    if errorlevel 1 goto failed
    echo Rebuild firebaseApp in Android Studio to include this computer's public certificate.
)
if /i "%~1"=="--server-only" goto server
if /i "%~1"=="--manual" goto server
if not "%~1"=="" (
    echo Usage: run-pair.cmd [--server-only or --manual]
    exit /b 1
)
:server
set "ADB=%LOCALAPPDATA%\Android\Sdk\platform-tools\adb.exe"
if defined ANDROID_HOME if exist "%ANDROID_HOME%\platform-tools\adb.exe" set "ADB=%ANDROID_HOME%\platform-tools\adb.exe"
if not exist "%ADB%" set "ADB=%USERPROFILE%\AppData\Local\Android\Sdk\platform-tools\adb.exe"
rem The cable is optional here. The API also serves the phone without it once that is set up.
if not exist "%ADB%" goto serve
"%ADB%" -d reverse --list | findstr /R /C:" tcp:8443 tcp:8443$" >nul
if errorlevel 1 (
    "%ADB%" -d reverse --no-rebind tcp:8443 tcp:8443
    if errorlevel 1 echo No phone on USB. Plug it in and run again to use the cable.
)
:serve
echo Android API - https://127.0.0.1:8443
echo Keep this window open. Run one instance of run-live.cmd for the Telegram bot.
"%PY%" -m cashback.pair_api --links
if errorlevel 1 goto failed
exit /b 0
:setup
echo API Python or libraries unavailable. Run setup-api.cmd first, then retry.
goto failed
:failed
pause
exit /b 1
