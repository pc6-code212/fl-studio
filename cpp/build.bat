@echo off
setlocal
set "CMAKE=C:\Program Files\Microsoft Visual Studio\18\Community\Common7\IDE\CommonExtensions\Microsoft\CMake\CMake\bin\cmake.exe"
if not exist "%CMAKE%" set "CMAKE=cmake"

if not exist "%~dp0build" mkdir "%~dp0build"

"%CMAKE%" -S "%~dp0." -B "%~dp0build" -G "Visual Studio 18 2026" -A x64
if errorlevel 1 exit /b 1

"%CMAKE%" --build "%~dp0build" --config Release --parallel
if errorlevel 1 exit /b 1

echo.
echo Build complete: %~dp0build\DawnDAW_artefacts\Release\Dawn DAW.exe
endlocal
