Set-Location (Split-Path -Parent $PSScriptRoot)
$ErrorActionPreference='Stop'
$env:DEALSENSE_DB_MODE='sqlite'
$env:SIM_DATABASE_URL='sqlite:///./.local/live-demo/sim.sqlite'
$env:CORE_DATABASE_URL=$env:DEALSENSE_DATABASE_URL='sqlite:///./.local/live-demo/core.sqlite'
$env:CORS_ORIGINS='http://localhost:3000,http://127.0.0.1:3000,http://localhost:3001,http://127.0.0.1:3001'
$env:DEALSENSE_EMBEDDING_CACHE_PATH="$PWD\.local\live-demo\embeddings.npz"
$env:HF_HUB_OFFLINE='1'
$env:TRANSFORMERS_OFFLINE='1'
$env:HF_HOME="$PWD\.local\hf"
$env:PYTHONDONTWRITEBYTECODE='1'
foreach ($db in 'core','sim') {
    if (!(Test-Path ".local/live-demo/$db.sqlite")) { throw "Missing live-demo $db database" }
}
if (Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue) { throw "Port 8000 is occupied" }
& .\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
