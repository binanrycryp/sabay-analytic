# Stops only the processes this folder started, by PID. Never a wildcard kill.
$ErrorActionPreference = "Continue"

$ops = $PSScriptRoot
$pidFile = Join-Path $ops "pids.json"
$stopMarker = Join-Path $ops "STOP_REQUESTED"

New-Item -ItemType File -Force -Path $stopMarker | Out-Null
if (-not (Test-Path $pidFile)) {
  Write-Host "No pids.json; nothing to stop."
  Remove-Item $stopMarker -Force
  exit 0
}

$pids = Get-Content $pidFile -Raw | ConvertFrom-Json -AsHashtable
foreach ($name in @("web", "api")) {
  $id = $pids[$name]
  if (-not $id) { continue }
  $proc = Get-Process -Id $id -ErrorAction SilentlyContinue
  if ($proc) {
    Write-Host "Stopping $name (pid $id)..."
    # /T also ends the `cmd.exe -> npx -> next` chain for the web build.
    & taskkill /PID $id /T /F | Out-Null
  } else {
    Write-Host "$name (pid $id) was not running."
  }
}

Remove-Item $pidFile -Force -ErrorAction SilentlyContinue
Remove-Item $stopMarker -Force -ErrorAction SilentlyContinue
Write-Host "Stopped."
