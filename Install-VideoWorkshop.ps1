[CmdletBinding()]
param(
    [string]$ProjectRoot = "C:\!CODE\TJAScener",
    [switch]$Apply
)

$ErrorActionPreference = "Stop"
$ProjectRoot = [System.IO.Path]::GetFullPath($ProjectRoot)
$MainPath = Join-Path $ProjectRoot "main.py"

$PayloadFiles = @(
    "video_library.py",
    "video_library_window.py",
    "video_assignment.py",
    "video_assignment_window.py",
    "open_video_library.py",
    "open_video_assignment.py"
)
$SupportFiles = @(
    "tja_catalog.py",
    "genre_folder_rules.json"
)

function Test-SameFilePath([string]$Source, [string]$Destination) {
    $sourceFull = [System.IO.Path]::GetFullPath($Source)
    $destinationFull = [System.IO.Path]::GetFullPath($Destination)
    return [string]::Equals(
        $sourceFull,
        $destinationFull,
        [System.StringComparison]::OrdinalIgnoreCase
    )
}

if (-not (Test-Path -LiteralPath $ProjectRoot -PathType Container)) {
    throw "Project folder not found: $ProjectRoot"
}
if (-not (Test-Path -LiteralPath $MainPath -PathType Leaf)) {
    throw "Could not find main.py at: $MainPath"
}

foreach ($name in ($PayloadFiles + $SupportFiles)) {
    $source = Join-Path $PSScriptRoot $name
    if (-not (Test-Path -LiteralPath $source -PathType Leaf)) {
        throw "Installer payload is incomplete. Missing: $source"
    }
}

# Prepare an idempotent main.py patch. Refuse to guess if the expected UI anchor
# has changed, rather than making an uncontrolled edit to the user's application.
$mainText = [System.IO.File]::ReadAllText($MainPath)
$importLine = "from video_assignment_window import VideoAssignmentWindow"
$importAnchor = "from multi_tool import MultiToolDialog"
$buttonText = '            text="Video Workshop",'
$newline = if ($mainText.Contains("`r`n")) { "`r`n" } else { "`n" }
$buttonBlock = @'
        ttk.Button(
            footer,
            text="Video Workshop",
            command=lambda: VideoAssignmentWindow(self.root),
        ).pack(side="right", padx=(8, 0))

'@
$buttonBlock = $buttonBlock -replace "`r?`n", $newline

$mainPatched = $mainText
$needsImport = -not $mainPatched.Contains($importLine)
$needsButton = -not $mainPatched.Contains($buttonText)

if ($needsImport) {
    if (-not $mainPatched.Contains($importAnchor)) {
        throw "main.py no longer contains the expected MultiTool import. No files were changed."
    }
    $mainPatched = $mainPatched.Replace($importAnchor, "$importAnchor$newline$importLine")
}

if ($needsButton) {
    $anchorPattern = '(?m)^        ttk\.Button\(\r?\n            footer,\r?\n            text="Multi-Tool",'
    $match = [regex]::Match($mainPatched, $anchorPattern)
    if (-not $match.Success) {
        throw "main.py no longer contains the expected Multi-Tool footer button. No files were changed."
    }
    $mainPatched = $mainPatched.Insert($match.Index, $buttonBlock)
}

Write-Host "TJAScener Video Workshop installer" -ForegroundColor Cyan
Write-Host "Project: $ProjectRoot"
Write-Host "Mode:    $(if ($Apply) { 'APPLY' } else { 'PREVIEW ONLY' })"
Write-Host "Backup:  .bak files are created only for TJA files changed by the assignment tool."
Write-Host ""
Write-Host "Files to install:"
foreach ($name in $PayloadFiles) {
    $target = Join-Path $ProjectRoot $name
    $source = Join-Path $PSScriptRoot $name
    if (Test-SameFilePath $source $target) {
        Write-Host "  KEEP    $name  (already in the project folder)"
    } elseif (Test-Path -LiteralPath $target) {
        Write-Host "  UPDATE  $name  (replace in place; no code-file backup)"
    } else {
        Write-Host "  CREATE  $name"
    }
}
foreach ($name in $SupportFiles) {
    $target = Join-Path $ProjectRoot $name
    if (Test-Path -LiteralPath $target) {
        Write-Host "  KEEP    $name  (existing catalog/rules file will not be overwritten)"
    } else {
        Write-Host "  CREATE  $name"
    }
}
if ($needsImport -or $needsButton) {
    Write-Host "  PATCH   main.py  (in place; no code-file backup)"
} else {
    Write-Host "  KEEP    main.py  (Video Workshop import and button already present)"
}

if (-not $Apply) {
    Write-Host ""
    Write-Host "Preview only. Re-run with -Apply to install." -ForegroundColor Yellow
    exit 0
}

# Install application modules without creating .bak files. TJA chart files are
# the only files that receive protected backups, and only when an assignment is
# actually applied by video_assignment.py.
foreach ($name in $PayloadFiles) {
    $source = Join-Path $PSScriptRoot $name
    $target = Join-Path $ProjectRoot $name
    if (Test-SameFilePath $source $target) {
        Write-Host "Already in destination, skipped: $name"
        continue
    }
    Copy-Item -LiteralPath $source -Destination $target -Force
    Write-Host "Installed: $name"
}
foreach ($name in $SupportFiles) {
    $source = Join-Path $PSScriptRoot $name
    $target = Join-Path $ProjectRoot $name
    if (-not (Test-Path -LiteralPath $target -PathType Leaf)) {
        Copy-Item -LiteralPath $source -Destination $target
    }
}

if ($needsImport -or $needsButton) {
    # Patch main.py in place. Per the requested backup policy, the installer
    # does not create .bak files for application source; only edited TJA charts
    # receive backups during an explicitly confirmed video assignment.
    $mainBytes = [System.IO.File]::ReadAllBytes($MainPath)
    $hasBom = ($mainBytes.Length -ge 3 -and $mainBytes[0] -eq 0xEF -and $mainBytes[1] -eq 0xBB -and $mainBytes[2] -eq 0xBF)
    $encoding = [System.Text.UTF8Encoding]::new($hasBom)
    [System.IO.File]::WriteAllText($MainPath, $mainPatched, $encoding)
    Write-Host "Patched main.py (no code-file backup)."
}

Write-Host ""
Write-Host "Video Workshop installed." -ForegroundColor Green
Write-Host "Launch TJAScener normally and use the new Video Workshop button."
Write-Host "Standalone launchers are also available: open_video_assignment.py and open_video_library.py"
