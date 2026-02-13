$ErrorActionPreference = 'Stop'

$Root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
Set-Location $Root

if (-not (Get-Command python -ErrorAction SilentlyContinue) -and -not (Get-Command py -ErrorAction SilentlyContinue)) {
    Write-Error "python or py launcher not found"
}

Write-Host "[INFO] Installing dependencies"
if (Get-Command py -ErrorAction SilentlyContinue) {
    py -m pip install --user -r requirements.txt
} else {
    python -m pip install --user -r requirements.txt
}

if (-not (Test-Path "config.yaml")) {
    Copy-Item "config.example.yaml" "config.yaml"
    Write-Host "[INFO] Created config.yaml from config.example.yaml"
} else {
    Write-Host "[INFO] config.yaml already exists (skipped)"
}

Write-Host "[INFO] Setup done"
Write-Host "[NEXT] Edit config.yaml, then run: python run_weekly_report.py --check-config --config config.yaml"
