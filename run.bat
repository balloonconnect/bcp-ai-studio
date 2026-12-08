@echo off
REM BCP AI Studio - first run sets up a virtual environment, later runs just start the app.
cd /d "%~dp0"
if not exist .venv (
    echo Setting up Python environment, one time only...
    py -3.12 -m venv .venv 2>nul || python -m venv .venv
    call .venv\Scripts\activate.bat
    python -m pip install --upgrade pip
    pip install -r requirements.txt
) else (
    call .venv\Scripts\activate.bat
)
set PYTHONPATH=%~dp0src
python -m bcp_studio
