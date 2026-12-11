param(
    [switch]$Launch
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$VenvPython = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
$Requirements = Join-Path $ProjectRoot "requirements.txt"

Write-Host "TJAScener Studio - Qt setup" -ForegroundColor Cyan
Write-Host "Project: $ProjectRoot"
Write-Host "Environment: $VenvPython"
Write-Host ""

if (-not (Test-Path $VenvPython)) {
    $PyLauncher = Get-Command py -ErrorAction SilentlyContinue
    if ($PyLauncher) {
        Write-Host "Creating isolated Python 3.13 environment..." -ForegroundColor Yellow
        & py -3.13 -m venv (Join-Path $ProjectRoot ".venv")
    } else {
        $PythonCommand = Get-Command python -ErrorAction SilentlyContinue
        if (-not $PythonCommand) {
            throw "Python was not found. Install 64-bit Python 3.13, then run this script again."
        }
        Write-Host "Creating isolated environment with the available Python..." -ForegroundColor Yellow
        & python -m venv (Join-Path $ProjectRoot ".venv")
    }
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path $VenvPython)) {
        throw "Virtual environment creation failed."
    }
}

Write-Host "Installing PySide6 into the prototype's private environment..." -ForegroundColor Yellow
& $VenvPython -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { throw "Could not update pip in the prototype environment." }
& $VenvPython -m pip install -r $Requirements
if ($LASTEXITCODE -ne 0) { throw "PySide6 installation failed. Check your internet connection and pip output." }

Write-Host "Checking Qt Quick imports..." -ForegroundColor Yellow
& $VenvPython -c "from PySide6.QtCore import __version__; from PySide6.QtQml import QQmlApplicationEngine; from PySide6.QtQuickControls2 import QQuickStyle; print('PySide6', __version__, '- Qt Quick imports OK')"
if ($LASTEXITCODE -ne 0) { throw "PySide6 validation failed." }

Write-Host ""
Write-Host "Setup complete. The existing TJAScener project was not modified." -ForegroundColor Green
if ($Launch) {
    Write-Host "Launching TJAScener Studio..." -ForegroundColor Cyan
    Push-Location $ProjectRoot
    try { & $VenvPython (Join-Path $ProjectRoot "app.py") }
    finally { Pop-Location }
}
