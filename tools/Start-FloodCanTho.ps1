# FloodCanTho local development launcher. No database or source edits.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root '.venv\Scripts\python.exe'
$frontend = Join-Path $root 'frontend'
$backendUrl = 'http://127.0.0.1:8000'
$frontendUrl = 'http://localhost:3000'

function Test-Listening([int]$Port) {
    return [bool](Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1)
}
function Test-Backend {
    try {
        $doc = Invoke-RestMethod "$backendUrl/openapi.json" -TimeoutSec 3
        $names = $doc.paths.PSObject.Properties.Name
        $profile = $doc.components.schemas.UpdateProfileRequest.properties.PSObject.Properties.Name
        return ($names -contains '/api/community/health' -and $names -contains '/api/auth/me' -and $profile -contains 'avatar_data')
    } catch { return $false }
}
function Test-Frontend {
    try {
        $page = Invoke-WebRequest "$frontendUrl/" -UseBasicParsing -TimeoutSec 3
        $vite = Invoke-WebRequest "$frontendUrl/@vite/client" -UseBasicParsing -TimeoutSec 3
        $proxy = Invoke-WebRequest "$frontendUrl/api/community/health" -UseBasicParsing -TimeoutSec 3
        return ($page.StatusCode -eq 200 -and $page.Content -match 'FloodCanTho' -and $vite.StatusCode -eq 200 -and $proxy.StatusCode -eq 200 -and $proxy.Headers['Content-Type'] -match 'application/json')
    } catch { return $false }
}
function Quote-PS([string]$Text) { return "'" + $Text.Replace("'", "''") + "'" }
function Start-Server([string]$Directory, [string]$Command, [string]$Title) {
    $body = '$Host.UI.RawUI.WindowTitle = ' + (Quote-PS $Title) + '; Set-Location -LiteralPath ' + (Quote-PS $Directory) + '; ' + $Command
    $encoded = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($body))
    Start-Process -FilePath (Join-Path $PSHOME 'powershell.exe') -ArgumentList @('-NoProfile','-NoExit','-EncodedCommand',$encoded) | Out-Null
}
function Wait-Ready([scriptblock]$Check, [string]$Name, [int]$Seconds) {
    $deadline = (Get-Date).AddSeconds($Seconds)
    do {
        if (& $Check) { Write-Host "[PASS] $Name ready" -ForegroundColor Green; return }
        Start-Sleep -Seconds 1
    } while ((Get-Date) -lt $deadline)
    throw "$Name not ready. Inspect its server terminal; no processes were stopped."
}

try {
    Write-Host '===== FLOODCANTHO LOCAL START ====='
    foreach ($file in @($python, (Join-Path $root 'backend\main.py'), (Join-Path $frontend 'package.json'), (Join-Path $frontend 'node_modules\vite\package.json'))) {
        if (-not (Test-Path -LiteralPath $file -PathType Leaf)) { throw "Required file not found: $file" }
    }
    if (-not (Get-Command npm.cmd -ErrorAction SilentlyContinue)) { throw 'npm.cmd not found. Check Node.js installation.' }
    if (Test-Listening 8000) {
        if (-not (Test-Backend)) { throw 'Port 8000 is occupied, but current FloodCanTho API could not be verified. Stop the correct old server manually.' }
        Write-Host '[PASS] Reusing verified backend on 8000' -ForegroundColor Green
    } else {
        $cmd = '& ' + (Quote-PS $python) + ' -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload --reload-dir backend'
        Start-Server $root $cmd 'FloodCanTho - Backend'
        Wait-Ready ${function:Test-Backend} 'Backend' 90
    }
    if (Test-Listening 3000) {
        if (-not (Test-Frontend)) { throw 'Port 3000 is occupied, but the Vite page and API proxy could not be verified. Inspect the existing server.' }
        Write-Host '[PASS] Reusing verified frontend on 3000' -ForegroundColor Green
    } else {
        Start-Server $frontend 'npm.cmd run dev -- --host 127.0.0.1 --port 3000 --strictPort' 'FloodCanTho - Frontend'
        Wait-Ready ${function:Test-Frontend} 'Frontend and API proxy' 90
    }
    Start-Process "$frontendUrl/"
    Write-Host '[PASS] Website opened. Keep both server terminals running.' -ForegroundColor Green
    exit 0
} catch {
    Write-Host ('[FAIL] ' + $_.Exception.Message) -ForegroundColor Red
    exit 1
}
