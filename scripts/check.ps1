# Runs every validation step. Exits non-zero on the first failure.
# Usage (from the repo root):  powershell -ExecutionPolicy Bypass -File scripts/check.ps1
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$py = Join-Path $root "backend/.venv/Scripts/python.exe"

function Invoke-Step($name, [scriptblock]$block) {
  Write-Host "`n== $name ==" -ForegroundColor Cyan
  & $block
  if ($LASTEXITCODE -ne 0) { Write-Host "FAILED: $name" -ForegroundColor Red; exit $LASTEXITCODE }
}

Push-Location (Join-Path $root "backend")
Invoke-Step "backend: ruff lint" { & $py -m ruff check app tests }
Invoke-Step "backend: ruff format" { & $py -m ruff format --check app tests }
Invoke-Step "backend: pytest" { & $py -m pytest -q }
Pop-Location

Invoke-Step "database: SQL parse" { & $py (Join-Path $root "scripts/check_sql.py") }

Push-Location (Join-Path $root "frontend")
Invoke-Step "frontend: typecheck" { npm run typecheck }
Invoke-Step "frontend: lint" { npm run lint }
Invoke-Step "frontend: tests" { npm test }
Invoke-Step "frontend: build" { npm run build }
Pop-Location

Write-Host "`nAll checks passed." -ForegroundColor Green
