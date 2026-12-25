@echo off
chcp 65001 > nul
cd /d "%~dp0"
set PYTHONPATH=src
echo [GeoAccess AI] Running FastAPI + MapLibre Dashboard on http://127.0.0.1:8000 ...
start "" http://127.0.0.1:8000
set "PYTHON_EXE=python"
"%PYTHON_EXE%" -u -m uvicorn api.main:app --host 127.0.0.1 --port 8000
pause
