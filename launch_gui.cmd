@echo off
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
  python gui_preflight.py %*
) else (
  py -3 gui_preflight.py %*
)
if errorlevel 1 pause
