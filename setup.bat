@echo off
setlocal
cd /d "%~dp0"
set PY=
where py >nul 2>nul && set PY=py -3
if not defined PY where python >nul 2>nul && set PY=python
if not defined PY echo Install Python 3.11 or newer from python.org, then run this again.& goto fail
%PY% -c "import sys; sys.exit(sys.version_info < (3, 11))" || (echo Python 3.11 or newer is needed.& goto fail)
where npm >nul 2>nul || (echo Install Node.js 20.19 or newer from nodejs.org, then run this again.& goto fail)
if not exist .env copy .env.example .env >nul && echo Created .env
echo.
echo Installing the backend...
if not exist backend\.venv %PY% -m venv backend\.venv || goto fail
backend\.venv\Scripts\python -m pip install -q -r backend\requirements-dev.txt || goto fail
echo Installing and building the frontend...
cd frontend
call npm install || goto fail
call npm run build || goto fail
cd ..
echo.
echo Setup finished. Run start.bat to open the app.
if not "%~1"=="auto" pause
exit /b 0
:fail
echo.
echo Setup did not finish. The message above says why.
pause
exit /b 1
