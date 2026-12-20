@echo off
cd /d "%~dp0"
"..\..\.venv\Scripts\python.exe" -m viewer --cohort outputs/runs/holdout12 --prefit research/2g/picks.json
if errorlevel 1 pause
