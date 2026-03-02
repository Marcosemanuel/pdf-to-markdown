@echo off
REM Run PDF to Markdown Converter in background (no console window)
REM Uses pythonw to run without console

cd /d "%~dp0.."

REM Check if Python is available
where python >nul 2>nul
if %ERRORLEVEL% neq 0 (
    echo ERROR: Python not found in PATH
    pause
    exit /b 1
)

REM Get pythonw path from python path
for /f "delims=" %%i in ('python -c "import sys; print(sys.prefix)"') do set PYTHON_PREFIX=%%i
set PYTHONW=%PYTHON_PREFIX%\pythonw.exe

if not exist "%PYTHONW%" (
    echo ERROR: pythonw.exe not found at %PYTHONW%
    echo Falling back to python.exe with hidden window...
    start /min "" python -m app.server
    exit /b 0
)

echo Starting PDF to Markdown Converter in background...
echo Dashboard: http://127.0.0.1:8787/
echo.
echo Process will continue running in background.
echo Use Task Manager to stop, or visit dashboard and click Stop.

start "" "%PYTHONW%" -m app.server

echo.
echo Started successfully!
timeout /t 3 >nul
