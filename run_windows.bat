@echo off
REM One-click local run for Windows: sets up the first time, then starts the app.
cd /d "%~dp0"
if not exist .venv (
    echo Creating virtual environment...
    python -m venv .venv
)
call .venv\Scripts\activate
pip install -q -r requirements.txt
python manage.py migrate --no-input
echo.
echo Pike CPQ is starting. Open http://127.0.0.1:8000 in your browser.
start "" http://127.0.0.1:8000
python manage.py runserver