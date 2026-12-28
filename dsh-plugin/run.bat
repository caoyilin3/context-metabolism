@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title Context Metabolism DSH plugin installer

if not exist "%~dp0install.ps1" (
  echo [ERROR] install.ps1 was not found next to run.bat.
  echo Keep run.bat inside the dsh-plugin folder and try again.
  echo.
  pause
  exit /b 1
)

set "PROFILE="
if defined DSH_PROFILE set "PROFILE=%DSH_PROFILE%"
if defined PROFILE goto :profile_ready

set "HOME_DIR=%DSH_HOME%"
if not defined HOME_DIR set "HOME_DIR=%USERPROFILE%\.dsh"

if exist "%HOME_DIR%\profiles\desktop\package.json" (
  set "PROFILE=desktop"
  goto :profile_ready
)
if exist "%HOME_DIR%\profiles\web\package.json" (
  set "PROFILE=web"
  goto :profile_ready
)
echo [ERROR] No DSH profile was found under "%HOME_DIR%\profiles".
echo Start DSH once, then run this file again.
echo.
pause
exit /b 1

:profile_ready
echo Installing Context Metabolism into DSH profile: %PROFILE%
echo.
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" -Profile "%PROFILE%"
set "RC=%ERRORLEVEL%"

echo.
if not "%RC%"=="0" (
  echo [ERROR] Installation failed with exit code %RC%.
  echo Send the messages above if you need help.
) else (
  echo [OK] Installation finished.
  echo Fully quit DSH, reopen it, and start a NEW conversation.
  echo The context_* tools should then be available.
)
echo.
pause
exit /b %RC%
