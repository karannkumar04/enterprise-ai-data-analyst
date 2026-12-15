@echo off
setlocal
cd /d "%~dp0backend"
if not exist .venv\Scripts\python.exe echo Run setup.bat first.& pause & exit /b 1
if not exist ..\frontend\dist\index.html echo The frontend is not built. Run setup.bat first.& pause & exit /b 1
echo Updating the database...
.venv\Scripts\python -m app.migrate
if errorlevel 1 echo.& echo Could not prepare the database. Check that MySQL is running and the MYSQL values in .env are right.& pause & exit /b 1
echo.
echo Open http://localhost:8000 in your browser. Press Ctrl+C here to stop.
start "" http://localhost:8000
.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
pause
