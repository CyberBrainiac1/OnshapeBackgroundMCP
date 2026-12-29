@echo off
cd /d "%~dp0"
".venv\Scripts\python.exe" session.py --login
if errorlevel 1 pause
