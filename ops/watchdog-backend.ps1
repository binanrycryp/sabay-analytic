# SPT backend watchdog.
# Runs every minute via Task Scheduler. If nothing is listening on port 8000,
# starts the FastAPI desk (uvicorn, venv python) detached, logging to
# C:\Users\ASUS\sabay\logs\backend-watchdog.log.
$port = 8000
$root = "C:\Users\ASUS\sabay"
$log = "$root\logs\backend-watchdog.log"

$listening = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
if ($listening) { exit 0 }

$stamp = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
Add-Content -Path $log -Value "$stamp port $port down - starting backend"

$python = "$root\backend\.venv\Scripts\python.exe"
if (-not (Test-Path $python)) { $python = "C:\Users\ASUS\AppData\Local\Programs\Python\Python312\python.exe" }

Start-Process -FilePath $python `
  -ArgumentList "-m","uvicorn","app.main:app","--host","127.0.0.1","--port","$port" `
  -WorkingDirectory "$root\backend" `
  -WindowStyle Hidden `
  -RedirectStandardOutput "$root\logs\backend-main.log" `
  -RedirectStandardError "$root\logs\backend-main.err.log"

# wait up to 30 s for the port, then record the outcome once
$ok = $false
for ($i = 0; $i -lt 15; $i++) {
  Start-Sleep -Seconds 2
  if (Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue) { $ok = $true; break }
}
if ($ok) { Add-Content -Path $log -Value "$stamp backend up" }
else { Add-Content -Path $log -Value "$stamp backend FAILED to come up - check backend-main.err.log" }
