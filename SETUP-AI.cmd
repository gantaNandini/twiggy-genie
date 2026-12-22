@echo off
setlocal
cd /d "%~dp0"
call START-WINDOWS.cmd --setup-ai
if errorlevel 1 exit /b 1
pause
