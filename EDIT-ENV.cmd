@echo off
setlocal
cd /d "%~dp0"
if exist ".env" goto edit
copy /-Y ".env.example" ".env" >nul
if errorlevel 1 goto failed
:edit
echo Edit GROQ_API_KEY in Notepad. Keep the file private.
echo Save it and restart START-WINDOWS.cmd.
notepad.exe ".env"
exit /b 0
:failed
echo Could not create .env. Extract the whole ZIP into a writable folder.
pause
exit /b 1
