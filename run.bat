@echo off
setlocal EnableExtensions
cd /d "%~dp0dsh-plugin"
if not exist "run.bat" (
  echo [ERROR] dsh-plugin\run.bat was not found.
  echo Keep the repository folders together and try again.
  echo.
  pause
  exit /b 1
)
call run.bat
exit /b %ERRORLEVEL%
