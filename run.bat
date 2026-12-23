@echo off
cd /d "%~dp0"
pip install -r requirements.txt -q
if errorlevel 1 (
    echo Failed to install dependencies.
    pause
    exit /b 1
)
python main.py run
if errorlevel 1 pause


