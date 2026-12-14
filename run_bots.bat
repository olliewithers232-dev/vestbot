@echo off
title vestbot supervisor (keep this window open)
cd /d "%~dp0"
echo ==================================================
echo  vestbot - paper trading bots + dashboard
echo  Folder: %CD%
echo ==================================================
python --version || (echo ERROR: python not found on PATH. Install Python 3.12+ and tick "Add to PATH". & pause & exit /b 1)
echo Checking/installing requirements (first run can take a few minutes)...
python -m pip install -q -r requirements.txt || (echo ERROR: pip install failed - see the message above. & pause & exit /b 1)
if not exist state mkdir state
echo Starting supervisor. The dashboard will open at http://localhost:8050 in about 20 seconds.
echo Leave this window open. Close it (or press Ctrl+C) to stop all bots.
start "" /min cmd /c "timeout /t 20 >nul & start http://localhost:8050"
python scripts\supervisor.py
echo.
echo The supervisor stopped. If there is an error above, copy it and send it to Claude.
pause
