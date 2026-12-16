param(
    [switch]$NoBrowser,
    [switch]$NewWorkspace
)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$localDirectory = Join-Path $projectRoot 'infrastructure/database/.local/demonstration'
$runtimeFile = Join-Path $localDirectory 'runtime.json'
$currentFile = Join-Path $localDirectory 'current.json'
$backendPort = 8082
$frontendPort = 5174
$shellCommand = Get-Command pwsh -ErrorAction SilentlyContinue
if (-not $shellCommand) { $shellCommand = Get-Command powershell }
$shellExecutable = $shellCommand.Source
$buildManifestPath = Join-Path $projectRoot 'frontend/dist/siip-build.json'
if (-not (Test-Path -LiteralPath $buildManifestPath)) { throw 'Compiler l interface avec ./scripts/build-frontend-local.ps1 avant le lancement.' }
$buildManifest = Get-Content -LiteralPath $buildManifestPath -Raw | ConvertFrom-Json
$buildIndex = Join-Path $projectRoot 'frontend/dist/index.html'
if ($buildManifest.workspace -ne 'demonstration' -or $buildManifest.backendPort -ne $backendPort -or
    -not (Test-Path -LiteralPath $buildIndex) -or (Get-FileHash -LiteralPath $buildIndex -Algorithm SHA256).Hash.ToLowerInvariant() -ne $buildManifest.indexSha256) {
    throw 'La compilation ne correspond pas a cet espace. Executer ./scripts/build-frontend-local.ps1.'
}

function Test-RecordedProcess($Record) {
    if (-not $Record) { return $false }
    $runningProcess = Get-Process -Id $Record.pid -ErrorAction SilentlyContinue
    return $runningProcess -and $runningProcess.StartTime.ToUniversalTime().Ticks -eq ([datetime]$Record.startedAt).ToUniversalTime().Ticks
}

function Test-ListenerOwner([int]$ListenerPid, $Record) {
    if (-not (Test-RecordedProcess $Record)) { return $false }
    $ancestorPid = $ListenerPid
    for ($depth = 0; $depth -lt 4 -and $ancestorPid -gt 0; $depth++) {
        if ($ancestorPid -eq $Record.pid) { return $true }
        $ancestor = Get-CimInstance Win32_Process -Filter "ProcessId=$ancestorPid" -ErrorAction SilentlyContinue
        if (-not $ancestor) { return $false }
        $ancestorPid = [int]$ancestor.ParentProcessId
    }
    return $false
}

function Wait-LocalEndpoint([string]$Url) {
    for ($attempt = 0; $attempt -lt 30; $attempt++) {
        try {
            $reply = Invoke-WebRequest -Uri $Url -TimeoutSec 2 -UseBasicParsing
            if ($reply.StatusCode -eq 200) { return }
        } catch { }
        Start-Sleep -Seconds 1
    }
    throw "Service non prêt : $Url. Consulter les journaux locaux de démonstration."
}

if ((docker inspect --format '{{.State.Health.Status}}' siip-data-database-1) -ne 'healthy') {
    throw 'Démarrer Docker Desktop et la base du projet avant la démonstration.'
}
try { $aiHealth = Invoke-RestMethod -Uri 'http://127.0.0.1:8001/health' -TimeoutSec 5 }
catch { throw 'Démarrer le service IA local sur le port 8001 avant la démonstration.' }
if ($aiHealth.status -ne 'READY') { throw 'Le service IA ne signale pas READY.' }

$previousRuntime = if (Test-Path -LiteralPath $runtimeFile) { Get-Content -LiteralPath $runtimeFile -Raw | ConvertFrom-Json } else { $null }
$currentWorkspace = if (Test-Path -LiteralPath $currentFile) { Get-Content -LiteralPath $currentFile -Raw | ConvertFrom-Json } else { $null }
foreach ($service in @('backend','frontend')) {
    $servicePort = if ($service -eq 'backend') { $backendPort } else { $frontendPort }
    $listeners = @(Get-NetTCPConnection -State Listen -LocalPort $servicePort -ErrorAction SilentlyContinue)
    foreach ($listener in $listeners) {
        if ($NewWorkspace -or -not $previousRuntime -or -not $currentWorkspace -or
            $previousRuntime.database -ne $currentWorkspace.database -or
            -not (Test-ListenerOwner $listener.OwningProcess $previousRuntime.$service)) {
            throw "Le port $servicePort est occupé. Aucun processus existant n’est arrêté ou remplacé."
        }
    }
}

$pythonExecutable = Join-Path $projectRoot 'infrastructure/database/.venv/Scripts/python.exe'
$preparationArguments = @((Join-Path $PSScriptRoot 'prepare-demo-local.py'))
if ($NewWorkspace) { $preparationArguments += '--new' }
$preparationJson = & $pythonExecutable @preparationArguments
if ($LASTEXITCODE -ne 0) { throw 'Préparation interrompue ; aucune base existante ne doit être remplacée.' }
$workspace = $preparationJson | ConvertFrom-Json
if ($workspace.database -notmatch '^siip_test_pvdaq_demo[0-9]{8}[a-f0-9]{4}$') { throw 'Nom de copie de démonstration invalide.' }
$runtime = if ($previousRuntime -and $previousRuntime.database -eq $workspace.database) { $previousRuntime } else {
    [pscustomobject]@{database=$workspace.database;backend=$null;frontend=$null}
}
$logDirectory = Join-Path $localDirectory ($workspace.database + '/runtime/' + (Get-Date -Format 'yyyyMMdd-HHmmssfff'))
New-Item -ItemType Directory -Path $logDirectory -Force | Out-Null
$names = @('SIIP_BACKEND_PORT','VITE_SIIP_WORKSPACE','SERVER_SERVLET_SESSION_COOKIE_NAME')
$previousEnvironment = @{}
foreach ($name in $names) { $previousEnvironment[$name] = [Environment]::GetEnvironmentVariable($name,'Process') }
try {
    # Cookie names must differ: cookies on the same host are shared across ports.
    $env:SERVER_SERVLET_SESSION_COOKIE_NAME = 'SIIP_DEMO_SESSION'
    $env:SIIP_BACKEND_PORT = [string]$backendPort
    $env:VITE_SIIP_WORKSPACE = 'demonstration'
    if (-not (Test-RecordedProcess $runtime.backend)) {
        $backendScript = Join-Path $PSScriptRoot 'start-backend-local.ps1'
        $backendArguments = '-NoLogo -NoProfile -File "' + $backendScript + '" -Database ' + $workspace.database + ' -Port ' + $backendPort
        $backendProcess = Start-Process -FilePath $shellExecutable -ArgumentList $backendArguments -WorkingDirectory $projectRoot -WindowStyle Hidden -RedirectStandardOutput (Join-Path $logDirectory 'backend.stdout.log') -RedirectStandardError (Join-Path $logDirectory 'backend.stderr.log') -PassThru
        $runtime.backend = [pscustomobject]@{pid=$backendProcess.Id;startedAt=$backendProcess.StartTime.ToUniversalTime().ToString('O')}
        $runtime | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $runtimeFile
    }
    if ((Test-RecordedProcess $runtime.frontend) -and $runtime.frontend.mode -ne 'preview') {
        foreach ($listener in @(Get-NetTCPConnection -State Listen -LocalPort $frontendPort -ErrorAction SilentlyContinue)) {
            if (-not (Test-ListenerOwner $listener.OwningProcess $runtime.frontend)) { throw 'Proprietaire du port interface different. Aucun processus arrete.' }
        }
        $oldFrontend = Get-Process -Id $runtime.frontend.pid
        Stop-Process -Id $runtime.frontend.pid
        [void]$oldFrontend.WaitForExit(5000)
        $runtime.frontend = $null
    }
    if (-not (Test-RecordedProcess $runtime.frontend)) {
        $frontendProcess = Start-Process -FilePath (Get-Command node).Source -ArgumentList @('node_modules/vite/bin/vite.js','preview','--host','127.0.0.1','--port',[string]$frontendPort,'--strictPort') -WorkingDirectory (Join-Path $projectRoot 'frontend') -WindowStyle Hidden -RedirectStandardOutput (Join-Path $logDirectory 'frontend.stdout.log') -RedirectStandardError (Join-Path $logDirectory 'frontend.stderr.log') -PassThru
        $runtime.frontend = [pscustomobject]@{pid=$frontendProcess.Id;startedAt=$frontendProcess.StartTime.ToUniversalTime().ToString('O');mode='preview'}
        $runtime | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $runtimeFile
    }
} finally {
    foreach ($name in $names) { [Environment]::SetEnvironmentVariable($name,$previousEnvironment[$name],'Process') }
}
Wait-LocalEndpoint "http://127.0.0.1:$backendPort/api/security/csrf"
Wait-LocalEndpoint "http://127.0.0.1:$frontendPort/connexion"
Wait-LocalEndpoint "http://127.0.0.1:$frontendPort/api/security/csrf"
if (-not $NoBrowser) { Start-Process -FilePath "http://127.0.0.1:$frontendPort/connexion" }
[pscustomobject]@{url="http://127.0.0.1:$frontendPort/connexion";database=$workspace.database;reused=$workspace.reused;instructionsFile=$workspace.instructions_file;logs=$logDirectory} | ConvertTo-Json
