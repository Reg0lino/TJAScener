@echo off
setlocal
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Create-TJAScener-Shortcuts.ps1"
if errorlevel 1 (
    echo.
    echo TJAScener shortcut creation failed. Review the error above.
    pause
    exit /b 1
)
echo.
echo You can now open TJAScener from the Start Menu and pin that entry.
pause
exit /b 0
