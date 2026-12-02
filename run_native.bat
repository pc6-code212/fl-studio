@echo off
title FL Studio (Python Native)
set "ROOT=%~dp0"
if not exist "%ROOT%backend\venv313\Scripts\python.exe" (
  echo Missing backend\venv313. Create it with Python 3.13 and install native\requirements.txt.
  pause
  exit /b 1
)
"%ROOT%backend\venv313\Scripts\python.exe" "%ROOT%native\main.py"
if errorlevel 1 pause
