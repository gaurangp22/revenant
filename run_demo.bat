@echo off
setlocal
cd /d "%~dp0"
echo ================================================
echo  VecContract demo
echo ================================================
echo.
if exist ".venv\installed.ok" goto installed
echo First run: creating a Python environment and installing (1-2 minutes)...
python -m venv .venv
if errorlevel 1 py -3 -m venv .venv
if errorlevel 1 goto nopython
".venv\Scripts\python.exe" -m pip install --quiet -e ".[dev]"
if errorlevel 1 goto fail
echo ok> ".venv\installed.ok"
:installed
set MODE=
docker info >nul 2>nul
if errorlevel 1 goto nodocker
echo Starting the Qdrant database (docker compose up -d)...
docker compose up -d
if errorlevel 1 goto nodocker
goto run
:nodocker
echo.
echo Docker Desktop is not running, so steps 3 and 4 (real database) are skipped.
echo Start Docker Desktop, wait until it says "running", and run this file again.
set MODE=--offline
:run
echo.
".venv\Scripts\python.exe" scripts\demo.py %MODE% %*
echo.
pause
exit /b 0
:nopython
echo.
echo Python was not found. Install Python 3.11 from python.org and tick
echo "Add python.exe to PATH" on the first installer screen, then run this file again.
pause
exit /b 1
:fail
echo.
echo Installation failed. Read the messages above, or delete the .venv folder and try again.
pause
exit /b 1
