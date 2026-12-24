@echo off
setlocal
cd /d "%~dp0..\mobile"
if not exist config\app.json (
  echo Run setup_mobile.bat and configure mobile\config\app.json first.
  exit /b 1
)
if not exist android\app\src\main\AndroidManifest.xml (
  echo Run setup_mobile.bat first.
  exit /b 1
)
call flutter pub get
if errorlevel 1 exit /b 1
call flutter build apk --release --dart-define-from-file=config/app.json
if errorlevel 1 exit /b 1
echo APK: %CD%\build\app\outputs\flutter-apk\app-release.apk
