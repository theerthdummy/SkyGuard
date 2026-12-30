# SkyGuard - Start both Backend (FastAPI) and Frontend (React + Vite)
# Usage: .\start_all.ps1

$ErrorActionPreference = "Stop"

$Root = $PSScriptRoot
$BackendDir = Join-Path $Root "backend"
$FrontendDir = Join-Path $Root "frontend"
$UvicornExe = Join-Path $BackendDir ".venv\Scripts\uvicorn.exe"

if (-not (Test-Path $UvicornExe)) {
    Write-Error "Backend virtual environment not found at '$UvicornExe'. Create it first before running start_all.ps1."
    exit 1
}

if (-not (Test-Path (Join-Path $FrontendDir "node_modules"))) {
    Write-Error "Frontend node_modules not found in '$FrontendDir'. Run 'npm install' in frontend first."
    exit 1
}

Write-Host "Starting SkyGuard Backend (FastAPI) on http://127.0.0.1:8000 ..." -ForegroundColor Cyan
Start-Process powershell -WorkingDirectory $BackendDir -ArgumentList @(
    "-NoExit",
    "-Command",
    "& '.\.venv\Scripts\uvicorn.exe' app.main:app --reload --host 127.0.0.1 --port 8000"
)

Write-Host "Starting SkyGuard Frontend (Vite) on http://127.0.0.1:5173 ..." -ForegroundColor Cyan
Start-Process powershell -WorkingDirectory $FrontendDir -ArgumentList @(
    "-NoExit",
    "-Command",
    "npm run dev -- --host 127.0.0.1 --port 5173"
)

Write-Host ""
Write-Host "Both SkyGuard services launched in separate PowerShell windows:" -ForegroundColor Green
Write-Host "  Frontend : http://127.0.0.1:5173/"
Write-Host "  Backend  : http://127.0.0.1:8000"
Write-Host "  API Docs : http://127.0.0.1:8000/docs"
Write-Host "Close the spawned windows or press Ctrl+C inside them to stop."
