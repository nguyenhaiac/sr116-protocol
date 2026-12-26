@echo off
set /p "duration=Recording seconds (Enter for 10): "
if not defined duration set "duration=10"
"%~dp0.venv\Scripts\python.exe" "%~dp0record.py" "%duration%"
pause
