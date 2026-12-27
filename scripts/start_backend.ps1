param(
    [string]$ProjectRoot = "",
    [string]$HostAddress = "127.0.0.1",
    [int]$Port = 8000
)

$ErrorActionPreference = "Stop"
if (-not $ProjectRoot) {
    $ProjectRoot = Split-Path -Parent $PSScriptRoot
}
$ProjectRoot = (Resolve-Path $ProjectRoot).Path
$python = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    throw "Existing project virtualenv Python not found: $python"
}
if (-not (Test-Path (Join-Path $ProjectRoot "backend\app\main.py"))) {
    throw "Not the FinBase project root: $ProjectRoot"
}

$listener = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
if ($listener) {
    $owners = ($listener | Select-Object -ExpandProperty OwningProcess -Unique) -join ", "
    throw "Port $Port already has a listener (PID(s): $owners). Refusing to start a duplicate backend."
}

$env:OPENBLAS_NUM_THREADS = "1"
$env:OMP_NUM_THREADS = "1"
$env:MKL_NUM_THREADS = "1"
$env:NUMEXPR_NUM_THREADS = "1"
Set-Location $ProjectRoot
Write-Host "Starting FinBase API from $ProjectRoot on ${HostAddress}:$Port (one worker). Ctrl+C to stop."
& $python -m uvicorn backend.app.main:app --host $HostAddress --port $Port --workers 1
if ($LASTEXITCODE -ne 0) {
    throw "Uvicorn exited with code $LASTEXITCODE. Review the startup output above."
}
