@echo off
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0run-lab.ps1" %*
if errorlevel 1 (
  echo.
  echo The run failed. See results\bootstrap-*.txt and results\*\session.log.
)
pause
