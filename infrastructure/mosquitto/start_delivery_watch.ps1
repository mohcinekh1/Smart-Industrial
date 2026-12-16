param(
    [string]$RunName = 'default',
    [int]$TimeoutSeconds = 1800,
    [int]$PollMs = 10000
)
$ErrorActionPreference = 'Stop'
if ($RunName -notmatch '^[a-z0-9_-]{1,32}$' -or $TimeoutSeconds -lt 1 -or $TimeoutSeconds -gt 604800 -or $PollMs -lt 1000 -or $PollMs -gt 60000) {
    throw 'Nom ou parametres de surveillance invalides.'
}
$projectRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$localPath = Join-Path $PSScriptRoot '.local/connection.json'
$databasePath = Join-Path $projectRoot 'infrastructure/database/.env'
$watchPath = Join-Path $PSScriptRoot ".local/watch-$RunName.json"
if (!(Test-Path -LiteralPath $localPath) -or !(Test-Path -LiteralPath $databasePath)) { throw 'Recette MQTT non configuree.' }
$local = Get-Content -LiteralPath $localPath -Raw | ConvertFrom-Json
if ($local.database -notmatch '^siip_test_mqtt_[a-f0-9]{12}$') { throw 'Base MQTT de recette exigee.' }
$database = Get-Content -LiteralPath $databasePath -Raw | ConvertFrom-StringData
if (!$database.SIIP_DB_PASSWORD) { throw 'Mot de passe PostgreSQL local absent.' }
if (!(Test-Path -LiteralPath $watchPath)) {
    $watch = @{ source_id=$local.source_id; since=[DateTime]::UtcNow.ToString('o'); timeout_seconds=$TimeoutSeconds }
    $stream = [System.IO.File]::Open($watchPath, [System.IO.FileMode]::CreateNew, [System.IO.FileAccess]::Write, [System.IO.FileShare]::None)
    try {
        $writer = [System.IO.StreamWriter]::new($stream, [System.Text.UTF8Encoding]::new($false))
        try { $writer.Write(($watch | ConvertTo-Json)) } finally { $writer.Dispose() }
    } finally { $stream.Dispose() }
}
$watch = Get-Content -LiteralPath $watchPath -Raw | ConvertFrom-Json
if ($watch.source_id -ne $local.source_id -or $watch.timeout_seconds -ne $TimeoutSeconds) {
    throw 'Configuration existante differente : conserver la configuration ou utiliser un autre nom apres cloture.'
}
$names=@('SPRING_PROFILES_ACTIVE','SIIP_JDBC_URL','SIIP_DB_USER','SIIP_DB_PASSWORD',
    'SIIP_MQTT_INSTALLATION_ID','SIIP_MQTT_SENSOR_ID','SIIP_MQTT_SOURCE_ID',
    'SIIP_WATCH_SINCE','SIIP_WATCH_TIMEOUT_SECONDS','SIIP_WATCH_POLL_MS')
$previous=@{}
foreach ($name in $names) { $previous[$name]=[Environment]::GetEnvironmentVariable($name,'Process') }
try {
    $port=if ($database.SIIP_DB_PORT) { $database.SIIP_DB_PORT } else { '5432' }
    $env:SPRING_PROFILES_ACTIVE='mqtt-watch-local'
    $env:SIIP_JDBC_URL="jdbc:postgresql://127.0.0.1:$port/$($local.database)"
    $env:SIIP_DB_USER='siip_owner'
    $env:SIIP_DB_PASSWORD=$database.SIIP_DB_PASSWORD
    $env:SIIP_MQTT_INSTALLATION_ID=$local.installation_id
    $env:SIIP_MQTT_SENSOR_ID=$local.sensor_id
    $env:SIIP_MQTT_SOURCE_ID=$local.source_id
    $env:SIIP_WATCH_SINCE=([DateTimeOffset]$watch.since).ToUniversalTime().ToString('o')
    $env:SIIP_WATCH_TIMEOUT_SECONDS="$TimeoutSeconds"
    $env:SIIP_WATCH_POLL_MS="$PollMs"
    Push-Location (Join-Path $projectRoot 'backend')
    try {
        & .\mvnw.cmd --offline --batch-mode --no-transfer-progress spring-boot:run
        if ($LASTEXITCODE -ne 0) { throw 'Surveillance de recette arretee avec une erreur.' }
    } finally { Pop-Location }
} finally {
    foreach ($name in $names) { [Environment]::SetEnvironmentVariable($name,$previous[$name],'Process') }
}
