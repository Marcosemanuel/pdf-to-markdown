@echo off
REM Install Windows Task Scheduler task for auto-start on logon
REM Task Name: PCDT_PDF_TO_MD_DAEMON

setlocal

set TASK_NAME=PCDT_PDF_TO_MD_DAEMON
set SCRIPT_DIR=%~dp0
set PROJECT_DIR=%SCRIPT_DIR%..

REM Get absolute path
pushd "%PROJECT_DIR%"
set PROJECT_DIR_ABS=%CD%
popd

echo ============================================================
echo Installing Auto-Start Task: %TASK_NAME%
echo ============================================================
echo.

REM Check for admin rights
net session >nul 2>&1
if %ERRORLEVEL% neq 0 (
    echo WARNING: Not running as administrator.
    echo Some features may not work correctly.
    echo.
)

REM Check if Python is available
where python >nul 2>nul
if %ERRORLEVEL% neq 0 (
    echo ERROR: Python not found in PATH
    pause
    exit /b 1
)

REM Get Python path
for /f "delims=" %%i in ('where python') do (
    set PYTHON_PATH=%%i
    goto :found_python
)
:found_python

REM Get pythonw path
for /f "delims=" %%i in ('python -c "import sys; print(sys.prefix)"') do set PYTHON_PREFIX=%%i
set PYTHONW_PATH=%PYTHON_PREFIX%\pythonw.exe

echo Project Directory: %PROJECT_DIR_ABS%
echo Python Path: %PYTHON_PATH%
echo Pythonw Path: %PYTHONW_PATH%
echo.

REM Delete existing task if exists
schtasks /query /tn "%TASK_NAME%" >nul 2>nul
if %ERRORLEVEL% equ 0 (
    echo Removing existing task...
    schtasks /delete /tn "%TASK_NAME%" /f >nul 2>nul
)

REM Create scheduled task
echo Creating scheduled task...

REM Create the task to run at user logon
schtasks /create /tn "%TASK_NAME%" ^
    /tr "\"%PYTHONW_PATH%\" -m app.server" ^
    /sc onlogon ^
    /rl highest ^
    /f

if %ERRORLEVEL% equ 0 (
    echo.
    echo ============================================================
    echo SUCCESS: Task '%TASK_NAME%' created!
    echo ============================================================
    echo.
    echo The converter will automatically start when you log in.
    echo Dashboard: http://127.0.0.1:8787/
    echo.
    echo To start now: run_background.bat
    echo To remove: uninstall_autostart.bat
) else (
    echo.
    echo ERROR: Failed to create scheduled task.
    echo Try running this script as Administrator.
)

echo.
pause
