@echo off
cd /d "%~dp0"
where pyw >nul 2>nul
if %errorlevel%==0 (
    start "" pyw -3 run.pyw
    exit /b
)
where pythonw >nul 2>nul
if %errorlevel%==0 (
    start "" pythonw run.pyw
    exit /b
)
echo SWTOR 8.0 Lab requires 64-bit Python 3.11+ with tkinter.
echo Install Python from https://www.python.org/downloads/ (tick "Add python.exe to PATH"),
echo then run:  python -m pip install -r requirements.txt
pause
