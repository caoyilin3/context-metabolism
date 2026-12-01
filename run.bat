@echo off
chcp 65001 >nul
title kg_metabolism
cd /d "%~dp0"

set "PY=%~dp0.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=python"

"%PY%" main.py %*
set "CODE=%ERRORLEVEL%"
if not "%CODE%"=="0" pause
