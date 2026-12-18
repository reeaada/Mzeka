@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv-windows\Scripts\python.exe" (
    python -m venv .venv-windows
    if errorlevel 1 goto error
)
call ".venv-windows\Scripts\activate.bat"
if errorlevel 1 goto error
if not exist ".venv-windows\ready-0.0.23" (
    python -m pip install --upgrade pip
    if errorlevel 1 goto error
    python -m pip install -r requirements.txt
    if errorlevel 1 goto error
    python -m pip check
    if errorlevel 1 goto error
    echo OK>".venv-windows\ready-0.0.23"
)
python -B main.py
if not errorlevel 1 exit /b 0
:error
echo Mzeka failed to start. Check Python 3.11 to 3.14 and the messages above.
pause
exit /b 1
