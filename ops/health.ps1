# Probes both processes and the provider table. Exit code 1 when something that
# should be up is down.
$ErrorActionPreference = "Continue"
$root = Split-Path -Parent $PSScriptRoot

function Get-Json($url) {
  try {
    return Invoke-RestMethod -Uri $url -TimeoutSec 8
  } catch {
    return $null
  }
}

$api = Get-Json "http://127.0.0.1:8000/api/v1/health"
$web = $null
try {
  $web = (Invoke-WebRequest -Uri "http://127.0.0.1:3100/" -TimeoutSec 8 -UseBasicParsing).StatusCode
} catch { $web = $null }

$ok = $true
Write-Host "API  http://127.0.0.1:8000  $(if ($api) { 'UP' } else { 'DOWN' })"
if (-not $api) { $ok = $false }
Write-Host "WEB  http://127.0.0.1:3100  $(if ($web -eq 200) { 'UP' } else { 'DOWN' })"
if ($web -ne 200) { $ok = $false }

$providers = Get-Json "http://127.0.0.1:8000/api/v1/market-data/health"
if ($providers -and $providers.data) {
  Write-Host ""
  Write-Host "Market data (worst status: $($providers.data.status))"
  foreach ($p in $providers.data.providers) {
    Write-Host ("  {0,-12} {1,-12} {2}" -f $p.provider, $p.status, $p.detail)
  }
} else {
  Write-Host "Market data: no answer from /api/v1/market-data/health"
  $ok = $false
}

$disk = Get-PSDrive -Name ($root.Substring(0, 1))
$freeGb = [math]::Round($disk.Free / 1GB, 1)
Write-Host ""
Write-Host "Disk free: $freeGb GB"
if ($freeGb -lt 2) {
  Write-Host "WARNING: less than 2 GB free - the SQLite database and logs need room."
  $ok = $false
}

if (-not $ok) { exit 1 }
exit 0
