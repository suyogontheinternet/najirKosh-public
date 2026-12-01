@echo off
REM Scrape more judgements. Examples:
REM   scrape.bat --sample 500
REM   scrape.bat --years 2080 2079
REM   scrape.bat --all
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
.venv\Scripts\python.exe -m nkp.scraper %*
pause
