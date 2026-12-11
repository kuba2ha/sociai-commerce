@echo off
cd /d "%~dp0"
echo Stop SOCIAI server before updating.
pause
where py >nul 2>nul
if %errorlevel%==0 (
  py -3 update.py
) else (
  python update.py
)
if errorlevel 1 echo Update failed. See details above.
pause
