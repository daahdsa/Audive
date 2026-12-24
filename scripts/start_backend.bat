@echo off
setlocal
cd /d "%~dp0..\backend"
if not exist .venv\Scripts\python.exe (
    echo Run setup_backend.bat first.
    exit /b 1
)
.venv\Scripts\python.exe run.py
