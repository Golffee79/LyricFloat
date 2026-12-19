$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

if (-not (Test-Path ".venv")) {
    py -m venv .venv
}

.\.venv\Scripts\python.exe -m pip install --upgrade pip -q
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

Write-Host ""
Write-Host "LyricFloat Python environment is ready!"
Write-Host "Next step (restarts Spotify once):"
Write-Host "  .\.venv\Scripts\python.exe install_bridge.py"
Write-Host "Then launch LyricFloat:"
Write-Host "  .\.venv\Scripts\python.exe main.py"
