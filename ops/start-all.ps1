# Start the SABAY desk (backend + frontend) with logs, no duplicate instances.
$repo = Split-Path -Parent $PSScriptRoot
$logs = Join-Path $repo "logs"
New-Item -ItemType Directory -Force -Path $logs | Out-Null
$stamp = Get-Date -Format "yyyyMMdd"

function Find-Port($port) {
    (Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1)
}

if (-not (Find-Port 8000)) {
    Start-Process -FilePath (Join-Path $repo "backend\.venv\Scripts\python.exe") `
        -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000", "--no-proxy-headers" `
        -WorkingDirectory (Join-Path $repo "backend") `
        -RedirectStandardOutput (Join-Path $logs "backend-$stamp.log") `
        -RedirectStandardError (Join-Path $logs "backend-$stamp.err.log") `
        -WindowStyle Hidden
    Write-Host "backend started on :8000"
} else {
    Write-Host "backend already listening on :8000"
}

if (-not (Find-Port 3100)) {
    $env:SPT_DIST_DIR = ".next-prod"
    Start-Process -FilePath "cmd.exe" -ArgumentList "/c", "npx next start -p 3100" `
        -WorkingDirectory (Join-Path $repo "homepage") `
        -RedirectStandardOutput (Join-Path $logs "frontend-$stamp.log") `
        -RedirectStandardError (Join-Path $logs "frontend-$stamp.err.log") `
        -WindowStyle Hidden
    Write-Host "frontend started on :3100"
} else {
    Write-Host "frontend already listening on :3100"
}

Start-Sleep -Seconds 3
Write-Host ("health: " + (Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8000/api/v1/health).StatusCode)
