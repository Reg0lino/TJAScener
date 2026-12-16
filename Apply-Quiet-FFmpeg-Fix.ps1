$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path

$sourceFiles = @(
    'video_reel.py',
    'quick_cut_chopper.py',
    'video_chopper.py',
    'studio_data.py',
    'video_library.py'
)

foreach ($name in $sourceFiles) {
    $path = Join-Path $root $name
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) {
        throw "Required project file was not found: $name. No project files were changed."
    }
}
if (-not (Test-Path -LiteralPath (Join-Path $root 'quiet_processes.py') -PathType Leaf)) {
    throw 'quiet_processes.py is missing. Extract the complete ZIP into the project root first.'
}

$backupRoot = Join-Path $root 'BAK\Quiet-FFmpeg-Fix'
New-Item -ItemType Directory -Path $backupRoot -Force | Out-Null
$utf8NoBom = New-Object System.Text.UTF8Encoding($false)
$pending = @{}

foreach ($name in $sourceFiles) {
    $path = Join-Path $root $name
    $content = [System.IO.File]::ReadAllText($path)
    $newline = if ($content.Contains("`r`n")) { "`r`n" } else { "`n" }

    $runCount = [regex]::Matches($content, 'subprocess\.run\(').Count
    $popenCount = [regex]::Matches($content, 'subprocess\.Popen\(').Count
    $alreadyImported = $content -match '(?m)^from quiet_processes import run_hidden, popen_hidden\s*$'

    if (($runCount + $popenCount) -eq 0) {
        if ($alreadyImported) {
            $pending[$name] = $content
            continue
        }
        throw "$name: no subprocess.run/Popen call sites were found. No project files were changed."
    }

    if ($content -notmatch '(?m)^import subprocess\s*$') {
        throw "$name: expected 'import subprocess' was not found. No project files were changed."
    }

    if (-not $alreadyImported) {
        $content = [regex]::Replace(
            $content,
            '(?m)^import subprocess\s*$',
            { param($m) 'import subprocess' + $newline + 'from quiet_processes import run_hidden, popen_hidden' },
            1
        )
    }

    $content = $content.Replace('subprocess.run(', 'run_hidden(')
    $content = $content.Replace('subprocess.Popen(', 'popen_hidden(')

    if ($content -match 'subprocess\.(run|Popen)\(') {
        throw "$name: an unpatched subprocess call remains. No project files were changed."
    }
    $pending[$name] = $content
}

# Back up every original file before writing any updates.
foreach ($name in $sourceFiles) {
    $path = Join-Path $root $name
    $backupPath = Join-Path $backupRoot $name
    if (-not (Test-Path -LiteralPath $backupPath)) {
        Copy-Item -LiteralPath $path -Destination $backupPath
    }
}
foreach ($name in $sourceFiles) {
    [System.IO.File]::WriteAllText((Join-Path $root $name), [string]$pending[$name], $utf8NoBom)
}

Write-Host ''
Write-Host 'TJAScener FFmpeg/FFprobe console suppression installed.' -ForegroundColor Green
Write-Host 'Direct Python subprocess launches now use CREATE_NO_WINDOW on Windows.' -ForegroundColor Green
Write-Host "Original source backups: $backupRoot" -ForegroundColor DarkGray
Write-Host 'Qt-managed chop processes, progress handling, and cancellation were left unchanged.' -ForegroundColor DarkGray
