@echo off
cd /d "%~dp0"
"..\..\.venv\Scripts\python.exe" -m viewer.budget_demo
if errorlevel 1 pause
