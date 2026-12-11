@echo off
setlocal
cd /d "%~dp0"
py -3 main.py
if errorlevel 1 (
    echo.
    echo TJAScener exited with an error. Review the message above.
    pause
)
endlocal
