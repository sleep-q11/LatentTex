@echo off
cd /d "%~dp0"
"..\..\.venv\Scripts\python.exe" -m viewer --bcf
if errorlevel 1 pause
