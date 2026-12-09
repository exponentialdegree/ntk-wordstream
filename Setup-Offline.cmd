@echo off
cd /d "%~dp0"
where py >nul 2>nul
if not errorlevel 1 (py -3 setup_offline.py) else (python setup_offline.py)
pause
