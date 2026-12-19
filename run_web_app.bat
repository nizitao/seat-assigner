@echo off
cd /d "%~dp0"
echo Starting Seat Planner at http://localhost:8501
python web_server.py
pause
