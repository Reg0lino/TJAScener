@echo off
setlocal DisableDelayedExpansion

rem Keep delayed expansion disabled: the user's project path may contain "!".
rem Resolve all files relative to this launcher, never from a hard-coded drive path.
cd /d "%~dp0"
if errorlevel 1 goto path_error

if not exist ".venv\Scripts\python.exe" goto first_setup

goto run_app

:first_setup
echo TJAScener Studio has not been set up yet. Running isolated setup...
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Install-QtStudio.ps1" -Launch
if errorlevel 1 goto setup_error
exit /b 0

:run_app
"%~dp0.venv\Scripts\python.exe" "%~dp0app.py"
if errorlevel 1 goto launch_error
exit /b 0

:path_error
echo Could not enter the Studio folder. Check that the folder still exists.
goto failed

:setup_error
echo Studio setup failed. Review the messages above.
goto failed

:launch_error
echo TJAScener Studio exited with an error.
goto failed

:failed
pause
exit /b 1
