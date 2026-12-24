@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup_mobile.ps1"
exit /b %errorlevel%
