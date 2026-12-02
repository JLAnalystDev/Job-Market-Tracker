@echo off
setlocal
cd /d "%~dp0"
if not exist "logs" mkdir "logs"
call ".venv\Scripts\activate.bat"
if errorlevel 1 exit /b %ERRORLEVEL%
python "src\run_pipeline.py" >> "logs\run_weekly.log" 2>&1
exit /b %ERRORLEVEL%
