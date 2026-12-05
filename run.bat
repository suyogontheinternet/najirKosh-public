@echo off
REM NajirKosh - start the local web app (first run sets up the Python environment)
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
if not exist .venv\Scripts\python.exe (
  echo Setting up Python environment...
  python -m venv .venv || goto :err
  .venv\Scripts\python.exe -m pip install -r requirements.txt || goto :err
)
if not exist data\nkp.sqlite3 (
  echo No data yet - scraping the newest 200 judgements first ^(about 10 minutes^)...
  .venv\Scripts\python.exe -m nkp.scraper --sample 200
)
REM the server opens the browser itself once it is ready (see app.py)
.venv\Scripts\python.exe app.py || pause
goto :eof
:err
echo Setup failed. Make sure Python 3.8+ is installed and on PATH.
pause
