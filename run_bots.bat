@echo off
cd /d "%~dp0"
if not exist state mkdir state
python scripts\supervisor.py >> state\supervisor.log 2>&1
