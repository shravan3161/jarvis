@echo off
rem Makes the folder .venv with everything that Jarvis needs, and loads the speech models. It can be run again at any time.
cd /d "%~dp0"
py -3.13 --version >nul 2>&1
if errorlevel 1 goto nopython

echo 1 of 3: making a Python of its own for Jarvis
py -3.13 -m venv .venv
if errorlevel 1 goto failed

echo 2 of 3: loading the packages, which takes a few minutes
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto failed

echo 3 of 3: loading the speech models, about 230 MB
".venv\Scripts\python.exe" .github\checkup.py models
if errorlevel 1 goto failed

echo.
echo Done. Double-click Start Jarvis.
pause
exit /b 0

:nopython
echo Jarvis needs Python 3.13. Install it from https://www.python.org/downloads/ and run this again.
pause
exit /b 1

:failed
echo.
echo That didn't work. The lines above say why. Check the internet connection, close Jarvis if it is open, and run this again.
pause
exit /b 1
