# Start the existing consent-enabled local integration without creating a new database.
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path -Parent $PSScriptRoot)
if (Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue) {
    throw 'Port 8000 is already occupied. Check http://localhost:8000/health before restarting.'
}
$data = "$($PWD.Path.Replace('\','/'))/.local/audience-development/integration"
foreach ($db in 'sim.sqlite','core.sqlite') {
    if (!(Test-Path -LiteralPath "$data/$db" -PathType Leaf)) { throw "Missing existing database $db" }
}
$env:DEALSENSE_DB_MODE = 'sqlite'
$env:SIM_DATABASE_URL = "sqlite:///$data/sim.sqlite"
$env:DEALSENSE_DATABASE_URL = "sqlite:///$data/core.sqlite"
$env:CORE_DATABASE_URL = $env:DEALSENSE_DATABASE_URL
$env:CORS_ORIGINS = 'http://localhost:3000,http://127.0.0.1:3000,http://localhost:3001,http://127.0.0.1:3001'
$env:DEALSENSE_AUDIENCE_DB = "$data/sim.sqlite"
$env:DEALSENSE_AUDIENCE_ORIGINS = $env:CORS_ORIGINS
$env:DEALSENSE_AUDIENCE_HTTP = 'loopback'
$env:DEALSENSE_PRELOAD_AI = 'false'
$env:HF_HUB_OFFLINE = '1'
$env:TRANSFORMERS_OFFLINE = '1'
$env:PYTHONDONTWRITEBYTECODE = '1'
$provided = [bool]$env:DEALSENSE_AUDIENCE_SECRET
try {
    if (!$provided) {
        $key = Read-Host 'Existing local audience signing secret (see integration setup in README.md)' -AsSecureString
        $env:DEALSENSE_AUDIENCE_SECRET = [System.Net.NetworkCredential]::new('', $key).Password
    }
    & .\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
} finally {
    if (!$provided) { $env:DEALSENSE_AUDIENCE_SECRET = $null }
}
