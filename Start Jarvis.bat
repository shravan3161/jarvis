@echo off
cd /d "%~dp0"
if exist ".venv\Scripts\pythonw.exe" goto start
echo Start Jarvis only works inside the Jarvis folder.
echo If you moved it, put it back.
echo For the desktop, right-click it there and choose Show more options, Send to, Desktop (create shortcut).
echo If it is in its folder, the folder .venv is missing: double-click Set up Jarvis first.
pause
exit /b 1

:start
start "" ".venv\Scripts\pythonw.exe" -m jarvis
