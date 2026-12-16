param([switch]$NoBrowser)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$runtimeDirectory = Join-Path $projectRoot 'infrastructure/database/.local/platform'
New-Item -ItemType Directory -Path $runtimeDirectory -Force | Out-Null

function Test-Http([string]$Address) {
    try { return (Invoke-WebRequest -Uri $Address -UseBasicParsing -TimeoutSec 3).StatusCode -eq 200 }
    catch { return $false }
}
function Wait-Http([string]$Address, [int]$Attempts = 30) {
    for ($attempt = 0; $attempt -lt $Attempts; $attempt++) {
        if (Test-Http $Address) { return }
        Start-Sleep -Seconds 1
    }
    throw "Service indisponible : $Address. Consulter les journaux dans infrastructure/database/.local."
}

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) { throw 'Docker Desktop doit etre installe sur ce poste.' }
$containerStatus = $null
try { $containerStatus = & docker inspect --format '{{.State.Health.Status}}' siip-data-database-1 2>$null } catch { }
if (-not $containerStatus) {
    $dockerDesktop = 'C:/Program Files/Docker/Docker/Docker Desktop.exe'
    if (Test-Path -LiteralPath $dockerDesktop) {
        if (-not (Get-Process 'Docker Desktop' -ErrorAction SilentlyContinue)) {
            Start-Process -FilePath $dockerDesktop -WindowStyle Hidden | Out-Null
        }
        for ($attempt = 0; $attempt -lt 20; $attempt++) {
            $dockerReady = $false
            try { & docker info --format '{{.ServerVersion}}' 2>$null | Out-Null; $dockerReady = $LASTEXITCODE -eq 0 } catch { }
            if ($dockerReady) { break }
            Start-Sleep -Seconds 2
        }
    }
}
if ($containerStatus -ne 'healthy') {
    & docker compose --env-file (Join-Path $projectRoot 'infrastructure/database/.env') -f (Join-Path $projectRoot 'infrastructure/database/compose.yaml') up -d
    if ($LASTEXITCODE -ne 0) { throw 'La base ne peut pas demarrer. Verifier Docker Desktop et le fichier de configuration local.' }
    for ($attempt = 0; $attempt -lt 30; $attempt++) {
        $containerStatus = & docker inspect --format '{{.State.Health.Status}}' siip-data-database-1
        if ($containerStatus -eq 'healthy') { break }
        Start-Sleep -Seconds 1
    }
    if ($containerStatus -ne 'healthy') { throw 'La base ne signale pas un etat sain.' }
}

$aiUrl = 'http://127.0.0.1:8001/health'
if (-not (Test-Http $aiUrl)) {
    $listeners = @(Get-NetTCPConnection -State Listen -LocalPort 8001 -ErrorAction SilentlyContinue)
    if ($listeners.Count -gt 0) { throw 'Le port IA 8001 est occupe par un service indisponible. Aucun processus arrete.' }
    $python = Join-Path $projectRoot 'ai-service/.venv/Scripts/python.exe'
    $aiScript = Join-Path $projectRoot 'ai-service/run_local.py'
    if (-not (Test-Path -LiteralPath $python)) { throw 'Environnement Python IA manquant. Consulter le guide de lancement.' }
    $stamp = Get-Date -Format 'yyyyMMdd-HHmmssfff'
    $aiProcess = Start-Process -FilePath $python -ArgumentList @(('"' + $aiScript + '"'),'--port','8001') -WorkingDirectory $projectRoot -WindowStyle Hidden -RedirectStandardOutput (Join-Path $runtimeDirectory "ai-$stamp.stdout.log") -RedirectStandardError (Join-Path $runtimeDirectory "ai-$stamp.stderr.log") -PassThru
    [pscustomobject]@{pid=$aiProcess.Id;startedAt=$aiProcess.StartTime.ToUniversalTime().ToString('O')} | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $runtimeDirectory 'ai.json')
}
Wait-Http $aiUrl
$health = Invoke-RestMethod -Uri $aiUrl -TimeoutSec 5
if ($health.status -ne 'READY') { throw 'Le service IA ne signale pas READY.' }

Push-Location $projectRoot
try { & (Join-Path $PSScriptRoot 'start-demo-local.ps1') -NoBrowser }
finally { Pop-Location }
Wait-Http 'http://127.0.0.1:5174/'
# Keep old bookmarks usable: this entry redirects browser navigation to SIIP.
$legacyListeners = @(Get-NetTCPConnection -State Listen -LocalPort 5173 -ErrorAction SilentlyContinue)
if ($legacyListeners.Count -eq 0) {
    $stamp = Get-Date -Format 'yyyyMMdd-HHmmssfff'
    $entryProcess = Start-Process -FilePath (Get-Command node).Source -ArgumentList @('node_modules/vite/bin/vite.js','--host','127.0.0.1','--port','5173','--strictPort','--bypass-lock') -WorkingDirectory (Join-Path $projectRoot 'frontend') -WindowStyle Hidden -RedirectStandardOutput (Join-Path $runtimeDirectory "entry-$stamp.stdout.log") -RedirectStandardError (Join-Path $runtimeDirectory "entry-$stamp.stderr.log") -PassThru
    [pscustomobject]@{pid=$entryProcess.Id;startedAt=$entryProcess.StartTime.ToUniversalTime().ToString('O')} | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $runtimeDirectory 'entry.json')
    Wait-Http 'http://127.0.0.1:5173/'
}
Write-Host 'SIIP est pret : http://127.0.0.1:5174/'
if (-not $NoBrowser) { Start-Process -FilePath 'http://127.0.0.1:5174/' }
