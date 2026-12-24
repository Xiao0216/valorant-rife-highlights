@echo off
setlocal DisableDelayedExpansion
where python.exe >nul 2>nul
if errorlevel 1 (
  echo Please install Python 3.10+ and add it to PATH.
  pause
  exit /b 1
)
if "%~1"=="" (
  python -B "%~dp0scripts\smooth.py"
) else (
  python -B "%~dp0scripts\smooth.py" "%~f1"
)
if errorlevel 1 (
  pause
  exit /b 1
)
exit /b 0
