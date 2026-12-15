@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" py -3.12 -m venv .venv
if errorlevel 1 goto fail
".venv\Scripts\python.exe" -m pip install --index-url https://pypi.org/simple -r requirements.lock
if errorlevel 1 goto fail
".venv\Scripts\python.exe" -m pytest -q
if errorlevel 1 goto fail
exit /b 0
:fail
echo Setup failed. Python 3.12 x64 with py launcher is required.
pause
exit /b 1
