# Use a fresh pilot database. The ordinary launcher remains independent.
param([Parameter(Mandatory=$true)][string]$SaltRoot, [switch]$CheckOnly)
$ErrorActionPreference = 'Stop'
$source = (Resolve-Path -LiteralPath (Join-Path $SaltRoot 'src')).Path
if (!(Test-Path (Join-Path $source 'salt_runtime/compute/engine.py'))) {
    throw 'Select the extracted SALT-2.0.0-Windows folder with its src directory.'
}
$previousPath = $env:PYTHONPATH
$previousDb = $env:KH_DB
Push-Location "$PSScriptRoot/.."
try {
    $env:PYTHONPATH = $source
    $python = '.\.venv\Scripts\python.exe'
    $checkRuntime = @'
import sys
from pathlib import Path
import salt_runtime

expected = Path(sys.argv[1]) / "salt_runtime" / "__init__.py"
if not Path(salt_runtime.__file__).samefile(expected):
    sys.exit("Python loaded SALT from another folder.")
if getattr(salt_runtime, "__version__", None) != "2.0.0":
    sys.exit("This pilot requires the SALT 2.0.0 Windows kit.")
print("Verified SALT", salt_runtime.__version__)
'@
    $checkRuntime | & $python -B - $source
    if ($LASTEXITCODE) { throw 'SALT version or location check failed' }
    if ($CheckOnly) {
        & $python -m scripts.salt_benchmark
        if ($LASTEXITCODE) { throw 'SALT benchmark failed' }
        return
    }
    $env:KH_DB = Join-Path (Get-Location).Path "data/salt-pilot-$([guid]::NewGuid()).db"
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
