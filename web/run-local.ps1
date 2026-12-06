$ErrorActionPreference = "Stop"
$webDir = $PSScriptRoot
$root = Split-Path -Parent $webDir
$envFile = Join-Path $webDir ".env"
$example = Join-Path $webDir ".env.example"

if (-not (Test-Path $envFile)) {
    Copy-Item $example $envFile
    Write-Host "Created web/.env from the template." -ForegroundColor Yellow
    Write-Host "Fill in Supabase URL, publishable key, secret key and OAuth settings, then run this script again."
    exit 1
}

Get-Content $envFile | ForEach-Object {
    $line = $_.Trim()
    if (-not $line -or $line.StartsWith("#")) { return }
    $pair = $line -split "=", 2
    if ($pair.Count -eq 2) {
        $value = $pair[1].Trim().Trim('"').Trim("'")
        [Environment]::SetEnvironmentVariable($pair[0].Trim(), $value, "Process")
    }
}

$required = @("SUPABASE_URL", "SUPABASE_PUBLISHABLE_KEY", "SUPABASE_SECRET_KEY", "OAUTH_ENCRYPTION_KEY")
$missing = @($required | Where-Object { -not [Environment]::GetEnvironmentVariable($_, "Process") -or [Environment]::GetEnvironmentVariable($_, "Process").StartsWith("YOUR_") -or [Environment]::GetEnvironmentVariable($_, "Process").StartsWith("GENERATE_") })
if ($missing.Count -gt 0) {
    Write-Host ("Missing required settings in web/.env: " + ($missing -join ", ")) -ForegroundColor Red
    exit 1
}

$pythonEnv = Join-Path $root ".venv"
$python = Join-Path $pythonEnv "Scripts\python.exe"
if (-not (Test-Path $python)) {
    Write-Host "Creating Python environment and installing project requirements..." -ForegroundColor Cyan
    python -m venv $pythonEnv
    & $python -m pip install --upgrade pip
    & $python -m pip install -r (Join-Path $root "requirements.txt")
}

$config = [ordered]@{
    supabaseUrl = $env:SUPABASE_URL
    supabaseAnonKey = $env:SUPABASE_PUBLISHABLE_KEY
    apiBaseUrl = $env:API_PUBLIC_URL
}
$configJson = $config | ConvertTo-Json -Compress
Set-Content -Path (Join-Path $webDir "config.js") -Value "window.REELSPILOT_CONFIG = $configJson;" -Encoding UTF8

Write-Host "Starting ReelsPilot API and web interface..." -ForegroundColor Green
Start-Process powershell.exe -WorkingDirectory $root -ArgumentList @("-NoExit", "-Command", "& '$python' -m uvicorn web.server:app --host 127.0.0.1 --port 8000")
Start-Process powershell.exe -WorkingDirectory $root -ArgumentList @("-NoExit", "-Command", "& '$python' -m http.server 5500 --directory web")
Start-Sleep -Seconds 2
Start-Process "http://127.0.0.1:5500"
Write-Host "ReelsPilot Studio: http://127.0.0.1:5500" -ForegroundColor Green
Write-Host "API health: http://127.0.0.1:8000/api/health" -ForegroundColor Green
