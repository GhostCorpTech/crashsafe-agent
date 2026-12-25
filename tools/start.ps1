# Local development only. Prefer the already installed Python, frontend and lab binaries.
[CmdletBinding()]
param(
    [ValidateRange(1,65535)][int]$Port = 8080,
    [string]$PgBin = ""
)
$ErrorActionPreference = 'Stop'
Push-Location (Split-Path -Parent $PSScriptRoot)
$previousPythonPath = $env:PYTHONPATH
try {
    if (-not (Test-Path -LiteralPath .venv/Scripts/python.exe)) {
        & uv sync --locked
        if ($LASTEXITCODE -ne 0) { throw 'uv sync failed' }
    }
    if (-not (Test-Path -LiteralPath web/dist/index.html)) {
        & npm.cmd ci --prefix web --no-audit --no-fund
        if ($LASTEXITCODE -ne 0) { throw 'npm ci failed' }
        & npm.cmd run build --prefix web
        if ($LASTEXITCODE -ne 0) { throw 'Web build failed' }
    }
    if (-not $PgBin) {
        $portable = '.runtime/package/native/bin'
        if (Test-Path -LiteralPath "$portable/initdb.exe") {
            $PgBin = (Resolve-Path $portable).Path
        } else {
            $PgBin = Split-Path -Parent (Get-Command initdb.exe -ErrorAction Stop).Source
        }
    }
    $env:PYTHONPATH = "$PWD/src;$PWD"
    & ./.venv/Scripts/python.exe -m tools.local --pg-bin $PgBin --port $Port
    if ($LASTEXITCODE -ne 0) { throw 'The development stand stopped early.' }
}
finally {
    $env:PYTHONPATH = $previousPythonPath
    Pop-Location
}
