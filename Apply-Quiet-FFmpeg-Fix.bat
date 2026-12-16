@echo off
setlocal
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Apply-Quiet-FFmpeg-Fix.ps1"
set "RESULT=%ERRORLEVEL%"
echo.
if not "%RESULT%"=="0" (
    echo FFmpeg console suppression was NOT applied.
) else (
    echo FFmpeg console suppression applied successfully.
)
pause
exit /b %RESULT%
