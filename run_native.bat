@echo off
title FL Studio (Python Native)
set "ROOT=%~dp0"
set "PY=%ROOT%native\venv313\Scripts\python.exe"
if not exist "%PY%" (
  echo Missing native\venv313. Create it with Python 3.13 and install native\requirements.txt.
  echo See README.md for setup.
  pause
  exit /b 1
)
"%PY%" "%ROOT%native\main.py"
if errorlevel 1 pause
