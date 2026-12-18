@echo off
cd /d "%~dp0"
where py >nul 2>&1
if errorlevel 1 (
  python -B search.py
) else (
  py -3 -B search.py
)
if errorlevel 1 pause
