$ErrorActionPreference = 'Stop'
$env:REACT_APP_SITE = 'social'
$env:REACT_APP_API_URL = 'http://localhost:8000'
$env:PORT = '3000'
Set-Location (Split-Path -Parent $PSScriptRoot)
& .\node_modules\.bin\react-scripts.cmd start
