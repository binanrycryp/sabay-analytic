# Start the desk API (Windows PowerShell)
$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $here
if (-not (Test-Path ".venv")) {
  py -3.12 -m venv .venv
  .venv\Scripts\python.exe -m pip install --index-url https://pypi.org/simple -r requirements.txt
}
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
