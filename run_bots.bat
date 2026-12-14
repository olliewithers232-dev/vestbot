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
rem Live setup scanner for all 58 Vest markets (~200 MB RAM). Remove 'rem ' on the next line to enable it:
rem set VESTBOT_SCANNER=1
echo Dashboard: http://localhost:8050  (opens in about 20 seconds)
start "" /min cmd /c "timeout /t 20 >nul & start http://localhost:8050"
:loop
echo Starting supervisor at %date% %time%. Leave this window open; closing it stops the bots.
python scripts\supervisor.py
echo Supervisor stopped at %date% %time%. Restarting in 15 seconds (close this window to stop for good)...
timeout /t 15 >nul
goto loop
