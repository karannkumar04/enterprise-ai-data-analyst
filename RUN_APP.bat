@echo off
rem Sets the app up the first time, then opens it. Double-click this file.
cd /d "%~dp0"
if exist backend\.venv\Scripts\python.exe if exist frontend\dist\index.html goto run
echo First run: setting up. This can take several minutes. Keep this window open.
call "%~dp0setup.bat" auto
if errorlevel 1 exit /b 1
:run
call "%~dp0start.bat"
