@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  py -3.12 -m venv .venv
  if errorlevel 1 goto fail
)
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 goto fail
.venv\Scripts\python.exe -m relay.run demo
if errorlevel 1 goto fail
echo To use the microphone, run .venv\Scripts\python.exe -m relay.run mic
pause
exit /b 0
:fail
echo Check the Python 3.12 and Tesseract 5 installation steps in README.md.
pause
exit /b 1
