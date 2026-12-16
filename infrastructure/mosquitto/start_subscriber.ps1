$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$localPath = Join-Path $PSScriptRoot '.local/connection.json'
$databasePath = Join-Path $projectRoot 'infrastructure/database/.env'
if (!(Test-Path -LiteralPath $localPath) -or !(Test-Path -LiteralPath $databasePath)) {
    throw 'Configurer la base locale et la recette MQTT ; voir le bilan de phase 07.'
}
$local = Get-Content -LiteralPath $localPath -Raw | ConvertFrom-Json
if ($local.database -notmatch '^siip_test_mqtt_[a-f0-9]{12}$') { throw 'Base de recette MQTT exigée.' }
$database = Get-Content -LiteralPath $databasePath -Raw | ConvertFrom-StringData
if (!$database.SIIP_DB_PASSWORD) { throw 'Mot de passe PostgreSQL local absent.' }
$names = @('SPRING_PROFILES_ACTIVE', 'SIIP_JDBC_URL', 'SIIP_DB_USER', 'SIIP_DB_PASSWORD',
    'SIIP_MQTT_INSTALLATION_ID', 'SIIP_MQTT_SENSOR_ID', 'SIIP_MQTT_SOURCE_ID', 'SIIP_MQTT_USERNAME', 'SIIP_MQTT_PASSWORD')
$previous = @{}
foreach ($name in $names) { $previous[$name] = [Environment]::GetEnvironmentVariable($name, 'Process') }
try {
    $port = if ($database.SIIP_DB_PORT) { $database.SIIP_DB_PORT } else { '5432' }
    $env:SPRING_PROFILES_ACTIVE = 'mqtt-local'
    $env:SIIP_JDBC_URL = "jdbc:postgresql://127.0.0.1:$port/$($local.database)"
    $env:SIIP_DB_USER = 'siip_owner'
    $env:SIIP_DB_PASSWORD = $database.SIIP_DB_PASSWORD
    $env:SIIP_MQTT_INSTALLATION_ID = $local.installation_id
    $env:SIIP_MQTT_SENSOR_ID = $local.sensor_id
    $env:SIIP_MQTT_SOURCE_ID = $local.source_id
    $env:SIIP_MQTT_USERNAME = $local.consumer_user
    $env:SIIP_MQTT_PASSWORD = $local.consumer_password
    Push-Location (Join-Path $projectRoot 'backend')
    try {
        & .\mvnw.cmd --offline --batch-mode --no-transfer-progress spring-boot:run
        if ($LASTEXITCODE -ne 0) { throw 'Arret du client MQTT avec une erreur.' }
    } finally { Pop-Location }
} finally {
    foreach ($name in $names) { [Environment]::SetEnvironmentVariable($name, $previous[$name], 'Process') }
}
