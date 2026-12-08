@echo off
REM BCP AI Studio - first run sets up a Python environment; later runs only add anything new.
cd /d "%~dp0"
if not exist .venv (
    echo Setting up Python environment, one time only...
    py -3.12 -m venv .venv 2>nul || python -m venv .venv
    call .venv\Scripts\activate.bat
    python -m pip install --upgrade pip
) else (
    call .venv\Scripts\activate.bat
)
pip install -q --disable-pip-version-check -r requirements.txt
set PYTHONPATH=%~dp0src
python -m bcp_studio
