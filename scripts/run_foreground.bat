@echo off
REM Run PDF to Markdown Converter in foreground (with console)
REM Use this for debugging

cd /d "%~dp0.."
echo ============================================================
echo PDF to Markdown Converter - Foreground Mode
echo ============================================================
echo.
echo Starting server...
echo Access dashboard at: http://127.0.0.1:8787/
echo.
echo Press Ctrl+C to stop.
echo.

python -m app.server

pause
