@echo off
cd /d "%~dp0"
call setup.bat
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" -m PyInstaller --noconfirm LagunaPilot.spec
if errorlevel 1 exit /b 1
start "" /wait "dist\LagunaPilot\LagunaPilot.exe" --self-test
if errorlevel 1 exit /b 1
echo dist\LagunaPilot\LagunaPilot.exe
