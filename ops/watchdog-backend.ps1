# SPT backend watchdog.
# Runs every minute via Task Scheduler. If nothing is listening on port 8000,
# starts the FastAPI desk (uvicorn, venv python) detached, logging to
# C:\Users\ASUS\sabay\logs\backend-watchdog.log.
$port = 8000
$root = "C:\Users\ASUS\sabay"
$log = "$root\logs\backend-watchdog.log"
$lock = "$root\logs\backend-start.lock"

$listening = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
if ($listening) { exit 0 }

$stamp = Get-Date -Format "yyyy-MM-dd HH:mm:ss"

# One watchdog run at a time: Task Scheduler fires every minute while a cold boot
# can take ~110 s. Without this lock the next minute sees the port closed and
# launches a second uvicorn on the same port, causing bind errors and stale copies.
if (Test-Path $lock) {
  $age = (Get-Date) - (Get-Item $lock).LastWriteTime
  if ($age.TotalSeconds -lt 150) { exit 0 }
  Remove-Item $lock -Force -ErrorAction SilentlyContinue
}

# If a backend process already exists, give a young one time to finish booting;
# only a process older than 240 s with nothing listening is treated as stale.
$stale = @(Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object {
  $_.CommandLine -match 'uvicorn' -and $_.CommandLine -match 'app\.main:app'
})
if ($stale.Count -gt 0) {
  $now = Get-Date
  $young = @($stale | Where-Object { $_.CreationDate -and (($now - $_.CreationDate).TotalSeconds -lt 240) })
  if ($young.Count -gt 0) { exit 0 }
  Add-Content -Path $log -Value "$stamp port $port down - stopping $($stale.Count) stale uvicorn process(es)"
  foreach ($proc in $stale) { Stop-Process -Id $proc.ProcessId -Force -ErrorAction SilentlyContinue }
  Start-Sleep -Seconds 2
}

Set-Content -Path $lock -Value $stamp
Add-Content -Path $log -Value "$stamp port $port down - starting backend"

$python = "$root\backend\.venv\Scripts\python.exe"
if (-not (Test-Path $python)) { $python = "C:\Users\ASUS\AppData\Local\Programs\Python\Python312\python.exe" }

# --no-proxy-headers: uvicorn must not rewrite request.client from X-Forwarded-For;
# client-IP trust belongs only to SPT_TRUST_PROXY_HEADERS (app/core/deps.py).
Start-Process -FilePath $python `
  -ArgumentList "-m","uvicorn","app.main:app","--host","127.0.0.1","--port","$port","--no-proxy-headers" `
  -WorkingDirectory "$root\backend" `
  -WindowStyle Hidden `
  -RedirectStandardOutput "$root\logs\backend-main.log" `
  -RedirectStandardError "$root\logs\backend-main.err.log"

# wait up to 120 s for the port, then record the outcome once.
$ok = $false
for ($i = 0; $i -lt 60; $i++) {
  Start-Sleep -Seconds 2
  if (Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue) { $ok = $true; break }
}
Remove-Item $lock -Force -ErrorAction SilentlyContinue
if ($ok) { Add-Content -Path $log -Value "$stamp backend up" }
else { Add-Content -Path $log -Value "$stamp backend FAILED to come up - check backend-main.err.log" }
