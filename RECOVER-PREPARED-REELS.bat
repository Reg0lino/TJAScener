@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo TJAScener virtual environment was not found.
    echo Run this utility from the TJAScener project folder.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" "recover_prepared_reels.py" %*
set "RESULT=%ERRORLEVEL%"
echo.
if not "%RESULT%"=="0" echo Recovery utility exited with code %RESULT%.
pause
exit /b %RESULT%
