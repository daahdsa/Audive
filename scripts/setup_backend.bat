@echo off
setlocal
cd /d "%~dp0..\backend"
if not exist .venv\Scripts\python.exe (
    python -m venv .venv
    if errorlevel 1 exit /b 1
)
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 exit /b 1
if not exist .env copy .env.example .env
 echo Setup complete. Fill backend\.env before generating audio.
