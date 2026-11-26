@echo off
cd /d "%~dp0"
echo Starting Bhagwant University Official Portal...
start "" "http://127.0.0.1:8080"
python server.py
pause
