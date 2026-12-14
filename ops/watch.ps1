# Supervisor: restarts the pair with exponential backoff and gives up instead of
# crash-looping. Run it instead of start-all.ps1 when the machine is unattended.
$ErrorActionPreference = "Continue"

$root = Split-Path -Parent $PSScriptRoot
$ops = $PSScriptRoot
$logs = Join-Path $ops "logs"
New-Item -ItemType Directory -Force -Path $logs | Out-Null
$stopFile = Join-Path $ops "STOP_REQUESTED"
$failFile = Join-Path $logs "STOPPED.log"

function Rotate-Logs {
  Get-ChildItem $logs -Filter "*.log" | Where-Object { $_.LastWriteTime -lt (Get-Date).AddDays(-14) } | Remove-Item -Force -ErrorAction SilentlyContinue
}

$attempt = 0
$firstFailureAt = $null

while (-not (Test-Path $stopFile)) {
  Rotate-Logs
  $startedAt = Get-Date
  & (Join-Path $ops "start-all.ps1")

  # Wait for either process to disappear.
  $running = $true
  while ($running -and -not (Test-Path $stopFile)) {
    Start-Sleep -Seconds 20
    $apiUp = Get-Process -Name python -ErrorAction SilentlyContinue | Where-Object { $_.Path -like "*sabay*" }
    $webUp = Get-NetTCPConnection -LocalPort 3100 -State Listen -ErrorAction SilentlyContinue
    $running = (($apiUp -ne $null) -or ($webUp -ne $null))
  }

  if (Test-Path $stopFile) { break }

  $lifetime = (Get-Date) - $startedAt
  if ($lifetime.TotalMinutes -ge 10) {
    # A process that lived for a while is a normal crash, not a loop.
    $attempt = 0
    $firstFailureAt = $null
  } else {
    $attempt += 1
    if ($null -eq $firstFailureAt) { $firstFailureAt = Get-Date }
    if ($attempt -ge 5 -and ((Get-Date) - $firstFailureAt).TotalMinutes -le 5) {
      "Gave up after $attempt quick failures at $(Get-Date -Format o). See the api/web logs next to this file." |
        Set-Content -Path $failFile
      Write-Host "Gave up after $attempt quick failures. See $failFile"
      exit 1
    }
    $delay = [math]::Min(60, 5 * [math]::Pow(2, [math]::Max(0, $attempt - 1)))
    Write-Host "Restarting in $delay s (attempt $attempt)..."
    Start-Sleep -Seconds $delay
  }
}

Write-Host "Supervisor stopped."
