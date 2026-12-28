# Use a fresh pilot database. The ordinary launcher remains independent.
param([Parameter(Mandatory=$true)][string]$SaltRoot)
$ErrorActionPreference = 'Stop'
$source = (Resolve-Path (Join-Path $SaltRoot 'src')).Path
if (!(Test-Path (Join-Path $source 'salt_runtime/compute/engine.py'))) {
    throw 'Select the extracted SALT Integration folder with its src directory.'
}
$previousPath = $env:PYTHONPATH
$previousDb = $env:KH_DB
Push-Location "$PSScriptRoot/.."
try {
    $env:PYTHONPATH = $source
    $env:KH_DB = Join-Path (Get-Location).Path "data/salt-pilot-$([guid]::NewGuid()).db"
    $python = '.\.venv\Scripts\python.exe'
    & $python -m scripts.salt_benchmark --seed-pilot
    if ($LASTEXITCODE) { throw 'Could not prepare a fresh synthetic pilot.' }
    Write-Host "Synthetic database saved at $env:KH_DB"
    Write-Host 'Open http://127.0.0.1:8000 and create a test account.'
    & $python -m uvicorn backend.app:app --host 127.0.0.1 --port 8000 --no-access-log
} finally {
    $env:PYTHONPATH = $previousPath
    $env:KH_DB = $previousDb
    Pop-Location
}
