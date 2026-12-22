@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
if exist ".venv\Scripts\python.exe" goto ready
echo Creating a private Python environment for Twiggy Genie...
python -m venv .venv
if errorlevel 1 goto failed
:ready
".venv\Scripts\python.exe" run_local.py %*
if errorlevel 1 goto failed
exit /b 0
:failed
echo.
echo Setup or verification failed. Read the message above.
echo Extract the full ZIP, use Python 3.10-3.12 and connect to the internet for setup.
echo See START-HERE.txt for troubleshooting.
pause
exit /b 1
