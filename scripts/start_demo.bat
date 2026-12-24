@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0.."

echo Audive Demo Launcher v2.1 - backend reuse enabled

rem Must match API_BASE_URL embedded in the APK and backend PORT.
set "PORT=8000"
set "ADB="

where adb.exe >nul 2>&1
if not errorlevel 1 set "ADB=adb.exe"
if not defined ADB if defined ANDROID_HOME if exist "%ANDROID_HOME%\platform-tools\adb.exe" set "ADB=%ANDROID_HOME%\platform-tools\adb.exe"
if not defined ADB if defined ANDROID_SDK_ROOT if exist "%ANDROID_SDK_ROOT%\platform-tools\adb.exe" set "ADB=%ANDROID_SDK_ROOT%\platform-tools\adb.exe"
if not defined ADB if exist "%LOCALAPPDATA%\Android\sdk\platform-tools\adb.exe" set "ADB=%LOCALAPPDATA%\Android\sdk\platform-tools\adb.exe"

if not defined ADB (
    echo [ERROR] ADB not found. Install Android SDK Platform-Tools and add them to PATH.
    goto fail
)
if not exist "scripts\start_backend.bat" (
    echo [ERROR] Put this script in the Audive\scripts folder.
    goto fail
)

echo [1/3] Checking Android device...
"%ADB%" start-server
if errorlevel 1 goto fail
"%ADB%" devices
"%ADB%" get-state >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Connect one Android device via USB, enable USB debugging and authorize this PC.
    goto fail
)

echo [2/3] Configuring USB port forwarding...
"%ADB%" reverse tcp:%PORT% tcp:%PORT%
if errorlevel 1 (
    echo [ERROR] ADB reverse failed. Check the USB connection and device authorization.
    goto fail
)
"%ADB%" reverse --list

echo [3/3] Checking Audive backend on port %PORT%...
rem Check listeners first, then identify Audive by health and OpenAPI.
rem Exit codes: 0 = Audive running, 10 = free, 20 = occupied, 30 = check failed.
powershell.exe -NoProfile -NonInteractive -Command "$ErrorActionPreference='Stop'; $port=[int]$env:PORT; try { $listeners=@([System.Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners() | Where-Object { $_.Port -eq $port }); if ($listeners.Count -eq 0) { exit 10 } } catch { exit 30 }; try { $base='http://127.0.0.1:'+$port; $health=Invoke-RestMethod -Uri ($base+'/health') -TimeoutSec 3 -MaximumRedirection 0; $api=Invoke-RestMethod -Uri ($base+'/openapi.json') -TimeoutSec 3 -MaximumRedirection 0; if ($health.status -eq 'ok' -and $api.info.title -eq 'Audive API' -and $null -ne $api.paths.'/api/v1/articles'.get -and $null -ne $api.paths.'/api/v1/profiles'.post) { exit 0 } } catch {}; exit 20"
set "CHECK_RESULT=%ERRORLEVEL%"
if "%CHECK_RESULT%"=="0" goto existing
if "%CHECK_RESULT%"=="10" goto start_backend
if "%CHECK_RESULT%"=="20" goto occupied
echo [ERROR] Could not check the local TCP port. Check PowerShell and network settings.
goto fail

:existing
echo [OK] Audive backend is already running. Using the existing server.
echo Open Audive on your phone. You do not need to keep this window open.
echo.
pause
exit /b 0

:occupied
echo [ERROR] Port %PORT% is occupied, but a working Audive API could not be verified.
echo Check whether another program is listening or Audive is still starting.
echo No process has been stopped automatically.
powershell.exe -NoProfile -NonInteractive -Command "Get-NetTCPConnection -LocalPort %PORT% -State Listen -ErrorAction SilentlyContinue | Select-Object LocalAddress, LocalPort, OwningProcess | Format-Table -AutoSize"
goto fail

:start_backend
echo [OK] Port %PORT% is free. Starting Audive backend...
echo Open Audive on your phone once the server has started.
echo Keep this window open. Press Ctrl+C to stop the backend.
call "scripts\start_backend.bat"
if errorlevel 1 goto fail
exit /b 0

:fail
echo.
pause
exit /b 1
