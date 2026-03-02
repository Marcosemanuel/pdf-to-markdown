@echo off
REM Uninstall Windows Task Scheduler task
REM Task Name: PCDT_PDF_TO_MD_DAEMON

set TASK_NAME=PCDT_PDF_TO_MD_DAEMON

echo ============================================================
echo Uninstalling Auto-Start Task: %TASK_NAME%
echo ============================================================
echo.

REM Check if task exists
schtasks /query /tn "%TASK_NAME%" >nul 2>nul
if %ERRORLEVEL% neq 0 (
    echo Task '%TASK_NAME%' does not exist.
    echo Nothing to uninstall.
    echo.
    pause
    exit /b 0
)

REM Delete the task
echo Removing scheduled task...
schtasks /delete /tn "%TASK_NAME%" /f

if %ERRORLEVEL% equ 0 (
    echo.
    echo ============================================================
    echo SUCCESS: Task '%TASK_NAME%' removed!
    echo ============================================================
    echo.
    echo The converter will no longer auto-start on logon.
) else (
    echo.
    echo ERROR: Failed to remove task.
    echo Try running this script as Administrator.
)

echo.
pause
