param(
    [switch]$NoBrowser
)

$ErrorActionPreference = "Stop"
$projectRoot = $PSScriptRoot
Set-Location $projectRoot

$previousErrorAction = $ErrorActionPreference
$ErrorActionPreference = "Continue"
$pythonVersion = & python --version 2>&1
$pythonExitCode = $LASTEXITCODE
$ErrorActionPreference = $previousErrorAction
if ($pythonExitCode -ne 0 -or "$pythonVersion" -notmatch "^Python 3\.") {
    Write-Host "Python 3 is required but is not installed on this PC." -ForegroundColor Red
    Write-Host "Install Python 3.11 or newer from https://www.python.org/downloads/windows/" -ForegroundColor Yellow
    Write-Host "During setup, tick 'Add python.exe to PATH'. Then reopen VS Code and run this script again."
    exit 1
}

if (-not (Test-Path ".venv\Scripts\python.exe")) {
    python -m venv .venv
}

& .\.venv\Scripts\python.exe -m pip install --upgrade pip
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt

if (-not (Test-Path ".env")) {
    Copy-Item .env.example .env
    Write-Host "Created .env. Add GROQ_API_KEY there for live AI generation; offline demo mode also works." -ForegroundColor Yellow
}

if (-not $NoBrowser) {
    Start-Process "http://127.0.0.1:8000"
}

& .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
