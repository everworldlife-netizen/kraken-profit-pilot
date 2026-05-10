#Requires -Version 5.1
<#
.SYNOPSIS
    Windows PowerShell setup script for Kraken Profit Pilot.

.DESCRIPTION
    Handles the full first-time setup on Windows without requiring WSL or Git Bash.
    PowerShell aliases 'curl' to Invoke-WebRequest, which rejects Unix flags like
    -fsSL. This script uses native PowerShell equivalents throughout.

.EXAMPLE
    # From the repo root in PowerShell:
    .\scripts\setup.ps1
#>

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

function Write-Step([string]$msg) {
    Write-Host "`n==> $msg" -ForegroundColor Cyan
}

# ---------------------------------------------------------------------------
# Backend
# ---------------------------------------------------------------------------
Write-Step "Setting up backend"

Push-Location "$PSScriptRoot\..\backend"

Write-Step "Creating Python virtual environment"
python -m venv .venv

Write-Step "Activating virtual environment"
& ".\.venv\Scripts\Activate.ps1"

Write-Step "Installing Python dependencies"
pip install -r requirements.txt

if (-not (Test-Path ".env")) {
    Write-Step "Copying .env.example -> .env"
    Copy-Item .env.example .env
    Write-Host "Edit backend\.env and add your Kraken API keys before going live." -ForegroundColor Yellow
} else {
    Write-Host ".env already exists, skipping copy." -ForegroundColor DarkGray
}

Pop-Location

# ---------------------------------------------------------------------------
# Frontend
# ---------------------------------------------------------------------------
Write-Step "Setting up frontend"

Push-Location "$PSScriptRoot\..\frontend"

Write-Step "Installing Node dependencies"
npm install

Pop-Location

# ---------------------------------------------------------------------------
# Done
# ---------------------------------------------------------------------------
Write-Host "`nSetup complete." -ForegroundColor Green
Write-Host "Start the backend:  cd backend; .\.venv\Scripts\Activate.ps1; python run.py"
Write-Host "Start the frontend: cd frontend; npm run dev"
Write-Host "Then open http://localhost:3000"
