$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
Push-Location (Join-Path $projectRoot 'backend')
try {
  if (-not (Test-Path -LiteralPath '.env')) {
    $randomBytes = New-Object byte[] 48
    [System.Security.Cryptography.RandomNumberGenerator]::Fill($randomBytes)
    $jwtSecret = [Convert]::ToBase64String($randomBytes)
    Set-Content -LiteralPath '.env' -Value "JWT_SECRET=$jwtSecret`nDATABASE_URL=sqlite:///./mindvault.db" -Encoding utf8
  }
  uv sync --frozen
  if ($LASTEXITCODE -ne 0) { throw 'Python dependencies failed' }
  uv run alembic upgrade head
  if ($LASTEXITCODE -ne 0) { throw 'Migration failed' }
} finally { Pop-Location }
Push-Location (Join-Path $projectRoot 'frontend')
try {
  npm ci
  if ($LASTEXITCODE -ne 0) { throw 'Frontend dependencies failed' }
} finally { Pop-Location }
Write-Output 'Setup complete. See README.md to start the API, UI, and optional indexing worker.'
