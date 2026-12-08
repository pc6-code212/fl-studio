@echo off
setlocal
title FL Studio (C++ / JUCE)
set "ROOT=%~dp0"
set "EXE=%ROOT%cpp\build\DawnDAW_artefacts\Release\Dawn DAW.exe"

if not exist "%EXE%" (
  echo First run: building Dawn DAW, this can take a few minutes...
  call "%ROOT%cpp\build.bat"
  if errorlevel 1 (
    echo.
    echo Build failed. See the messages above.
    pause
    exit /b 1
  )
)

if not exist "%EXE%" (
  echo Missing executable: "%EXE%"
  pause
  exit /b 1
)

start "" "%EXE%"
endlocal
