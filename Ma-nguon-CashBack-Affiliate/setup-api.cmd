@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "PY=python"
if not exist "%PY%" set "PY=python"
if not exist ".venv\Scripts\python.exe" (
    "%PY%" -m venv .venv
    if errorlevel 1 goto failed
)
".venv\Scripts\python.exe" -c "import sys" >nul 2>&1
if errorlevel 1 (
    echo Checking whether the Python path can be repaired...
    "%PY%" -c "import pathlib,sys; v=pathlib.Path('.venv/pyvenv.cfg').read_text(encoding='utf-8'); sys.exit(not any(line.startswith('version = '+sys.version.split()[0].rsplit('.',1)[0]+'.') for line in v.splitlines()))"
    if errorlevel 1 goto mismatch
    "%PY%" -m venv --upgrade --without-pip .venv
    if errorlevel 1 goto failed
)
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements-api.txt -r requirements-qr.txt
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -m pip check
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -c "import fastapi, uvicorn, httpx, cryptography; print('FastAPI', fastapi.__version__)"
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -m cashback.pair_api --prepare
if errorlevel 1 goto failed
echo Setup OK. See README.md for the next steps.
exit /b 0
:mismatch
echo Use the same Python major.minor version as .venv\pyvenv.cfg. Existing environment preserved.
pause
exit /b 1
:failed
echo Setup failed. Check Python and access to PyPI.
pause
exit /b 1
