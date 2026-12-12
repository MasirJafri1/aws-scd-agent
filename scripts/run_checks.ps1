$ErrorActionPreference = "Stop"

$Py = ".\.venv\Scripts\python.exe"
if (-not (Test-Path $Py)) {
    Write-Error "Virtual environment interpreter not found at $Py"
    exit 1
}

Write-Host "=== 1. Ruff Lint ==="
& $Py -m ruff check .
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "=== 2. Offline Unit, Integration & UI Tests ==="
& $Py -m pytest tests/unit tests/integration tests/ui -q -m "not live"
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "=== 3. Pip Dependency Check ==="
& $Py -m pip check
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

if (Test-Path "infra\versions.tf") {
    Write-Host "=== 4. Terraform Format, Validate & Mocked Tests ==="
    terraform -chdir=infra fmt -check -recursive
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    terraform -chdir=infra validate
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    terraform -chdir=infra test
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

Write-Host "=== All Offline & IaC Checks Passed ==="
