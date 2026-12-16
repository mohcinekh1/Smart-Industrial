param([switch]$NoBrowser)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $projectRoot
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    throw 'Installer Docker Desktop, puis relancer Lancer_SIIP.cmd.'
}
if (-not (Test-Path -LiteralPath '.env')) {
    function New-LocalSecret {
        $bytes = New-Object byte[] 32
        $rng = [Security.Cryptography.RandomNumberGenerator]::Create()
        try { $rng.GetBytes($bytes) } finally { $rng.Dispose() }
        return ([BitConverter]::ToString($bytes)).Replace('-', '').ToLowerInvariant()
    }
    $content = [IO.File]::ReadAllText((Join-Path $projectRoot '.env.example'))
    $content = $content -replace '(?m)^SIIP_DB_PASSWORD=.*$', ('SIIP_DB_PASSWORD=' + (New-LocalSecret))
    $content = $content -replace '(?m)^SIIP_AI_API_KEY=.*$', ('SIIP_AI_API_KEY=' + (New-LocalSecret))
    [IO.File]::WriteAllText((Join-Path $projectRoot '.env'), $content, (New-Object Text.UTF8Encoding($false)))
    Write-Host 'Configuration locale creee. Donnees et comptes conserves aux prochains lancements.'
}
$settings = Get-Content -LiteralPath '.env' -Raw | ConvertFrom-StringData
$httpPort = if ($env:SIIP_HTTP_PORT) { [int]$env:SIIP_HTTP_PORT } elseif ($settings.SIIP_HTTP_PORT) { [int]$settings.SIIP_HTTP_PORT } else { 5174 }
if ($httpPort -lt 1024 -or $httpPort -gt 65535) { throw 'SIIP_HTTP_PORT doit etre compris entre 1024 et 65535.' }
$url = 'http://127.0.0.1:' + $httpPort + '/'
# Reuse an already running SIIP instance, including the author's native workspace.
try {
    $csrf = Invoke-RestMethod -Uri ($url + 'api/security/csrf') -TimeoutSec 3
    if ($csrf.headerName -eq 'X-CSRF-TOKEN' -and $csrf.token) {
        Write-Host ('SIIP est deja accessible : ' + $url)
        if (-not $NoBrowser) { Start-Process $url }
        exit 0
    }
} catch { }
Write-Host 'Verification de Docker...'
function Test-DockerEngine {
    $previousPreference = $ErrorActionPreference
    try {
        $ErrorActionPreference = 'Continue'
        & docker info *> $null
        return $LASTEXITCODE -eq 0
    } finally { $ErrorActionPreference = $previousPreference }
}
if (-not (Test-DockerEngine)) {
    $desktop = Join-Path $env:ProgramFiles 'Docker/Docker/Docker Desktop.exe'
    if (Test-Path -LiteralPath $desktop) { Start-Process -FilePath $desktop -WindowStyle Hidden }
    $deadline = (Get-Date).AddSeconds(120)
    do {
        Start-Sleep -Seconds 2
        if (Test-DockerEngine) { break }
    } while ((Get-Date) -lt $deadline)
    if (-not (Test-DockerEngine)) { throw 'Docker ne repond pas. Ouvrir Docker Desktop et attendre le demarrage du moteur Linux.' }
}
& docker compose version *> $null
if ($LASTEXITCODE -ne 0) { throw 'Docker Compose v2 est requis.' }
Write-Host 'Demarrage de SIIP. Le premier lancement telecharge et construit les images.'
& docker compose up --build -d --wait --wait-timeout 300
if ($LASTEXITCODE -ne 0) {
    Write-Host 'Consulter : docker compose logs initialize backend ai --tail=80'
    throw 'Demarrage incomplet. Aucun volume ni compte existant n a ete supprime.'
}
$response = Invoke-WebRequest -UseBasicParsing -Uri $url -TimeoutSec 10
if ($response.StatusCode -ne 200) { throw 'Interface web indisponible.' }
Write-Host ('Application prete : ' + $url)
Write-Host 'Comptes de demonstration : voir README.md. Mot de passe initial dans .env.'
if (-not $NoBrowser) { Start-Process $url }
