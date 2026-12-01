param(
    [switch]$SkipTests,
    [switch]$KeepBuild
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location -LiteralPath $Root

$Python = (Get-Command python -ErrorAction Stop).Source
Write-Host "Using Python: $Python"

if (-not $SkipTests) {
    Write-Host "Running engine tests..."
    & $Python -m unittest tests.test_engine -v
    if ($LASTEXITCODE -ne 0) { throw "Engine tests failed." }
    Write-Host "Running GUI smoke test..."
    & $Python "tests\ui_smoke.py"
    if ($LASTEXITCODE -ne 0) { throw "GUI smoke test failed." }
}

$DistRoot = Join-Path $Root "build\dist"
$WorkRoot = Join-Path $Root "build\work"
$SpecRoot = Join-Path $Root "build\spec"

Write-Host "Building the portable Windows application..."
& $Python -m PyInstaller `
    --noconfirm `
    --clean `
    --windowed `
    --noupx `
    --name "AddLogo" `
    --icon (Join-Path $Root "assets\addlogo.ico") `
    --version-file (Join-Path $Root "version_info.txt") `
    --add-data "$Root\assets;assets" `
    --distpath $DistRoot `
    --workpath $WorkRoot `
    --specpath $SpecRoot `
    --exclude-module numpy `
    --exclude-module pandas `
    --exclude-module matplotlib `
    --exclude-module scipy `
    --exclude-module PyQt5 `
    --exclude-module PySide6 `
    --exclude-module IPython `
    --exclude-module pytest `
    --exclude-module notebook `
    (Join-Path $Root "app.py")
if ($LASTEXITCODE -ne 0) { throw "PyInstaller build failed." }

$Built = Join-Path $DistRoot "AddLogo"
if (-not (Test-Path -LiteralPath (Join-Path $Built "AddLogo.exe"))) {
    throw "Build output was not found."
}

# The application is a portable folder: AddLogo.exe must stay with _internal.
$TargetInternal = Join-Path $Root "_internal"
if (Test-Path -LiteralPath $TargetInternal) {
    Remove-Item -LiteralPath $TargetInternal -Recurse -Force
}
Copy-Item -LiteralPath (Join-Path $Built "AddLogo.exe") -Destination (Join-Path $Root "AddLogo.exe") -Force
Copy-Item -LiteralPath (Join-Path $Built "_internal") -Destination $TargetInternal -Recurse -Force

$exe = Get-Item -LiteralPath (Join-Path $Root "AddLogo.exe")
Write-Host ("Build complete: {0} ({1:N1} MB)" -f $exe.FullName, ($exe.Length / 1MB))
Write-Host "You can start the app by double-clicking AddLogo.exe."

if (-not $KeepBuild) {
    Remove-Item -LiteralPath (Join-Path $Root "build") -Recurse -Force -ErrorAction SilentlyContinue
}
