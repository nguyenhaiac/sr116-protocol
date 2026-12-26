@echo off
echo Wear the ring and hold still. Each sensor can take up to one minute.
"%~dp0.venv\Scripts\python.exe" -u "%~dp0health.py" --measure
pause
