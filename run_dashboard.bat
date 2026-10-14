@echo off
setlocal
cd /d "%~dp0"
echo ================================================
echo  VecContract live dashboard
echo ================================================
if exist ".venv\installed.ok" goto installed
echo First run: creating a Python environment and installing (1-2 minutes)...
python -m venv .venv
if errorlevel 1 py -3 -m venv .venv
if errorlevel 1 goto nopython
".venv\Scripts\python.exe" -m pip install --quiet -e ".[dev]"
if errorlevel 1 goto fail
echo ok> ".venv\installed.ok"
:installed
docker info >nul 2>nul
if errorlevel 1 goto nodocker
echo Starting Qdrant 1.19.2 (port 6333) and Qdrant 1.19.0 (port 6335)...
docker compose up -d
goto run
:nodocker
echo.
echo Docker Desktop is not running: the charts work, the live Qdrant demos will say "offline".
echo Start Docker Desktop and run this file again to enable them.
:run
echo Opening http://localhost:8765 ... (close this window to stop)
".venv\Scripts\python.exe" scripts\dashboard.py
pause
exit /b 0
:nopython
echo Python was not found. Install Python 3.11 from python.org and tick "Add python.exe to PATH".
pause
exit /b 1
:fail
echo Installation failed. Delete the .venv folder and try again.
pause
exit /b 1
