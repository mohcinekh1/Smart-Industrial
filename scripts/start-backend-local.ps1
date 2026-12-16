param(
    [ValidatePattern('^siip_test_pvdaq_[a-z0-9]{8,20}$')]
    [string]$Database = 'siip_test_pvdaq_2bcb0ba943ac',
    [ValidateRange(1024,65535)][int]$Port = 8080,
    [ValidateRange(1024,65535)][int]$AiPort = 8001
)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$configuration = Get-Content -LiteralPath (Join-Path $projectRoot 'infrastructure/database/.env') -Raw | ConvertFrom-StringData
$aiDirectory = Join-Path $projectRoot 'ai-service'
$modelManifest = Get-Content -LiteralPath (Join-Path $aiDirectory 'anomaly/artifacts/v2/model_manifest.json') -Raw | ConvertFrom-Json
$internalKey = (Get-Content -LiteralPath (Join-Path $aiDirectory '.local/service-api-key.txt') -Raw).Trim()
if ($internalKey.Length -lt 32) { throw 'Cle interne IA absente ou invalide.' }
$names = @('SIIP_JDBC_URL','SIIP_DB_USER','SIIP_DB_PASSWORD','SIIP_AI_URL','SIIP_AI_API_KEY','SIIP_AI_MODEL_SHA256','SIIP_AI_FORECAST_SHA256','SERVER_PORT','SIIP_SIMULATION_PYTHON','SIIP_SIMULATION_BRIDGE','SIIP_SIMULATION_PROFILE','SIIP_SIMULATION_PROFILE_SHA256','SIIP_SIMULATION_PANEL_PROFILE','SIIP_SIMULATION_PANEL_PROFILE_SHA256')
$previous = @{}
foreach ($name in $names) { $previous[$name] = [Environment]::GetEnvironmentVariable($name,'Process') }
try {
    $dbPort = if ($configuration.SIIP_DB_PORT) { $configuration.SIIP_DB_PORT } else { '5432' }
    $env:SIIP_JDBC_URL = "jdbc:postgresql://127.0.0.1:$dbPort/$Database"
    $env:SIIP_DB_USER = 'siip_owner'
    $env:SIIP_DB_PASSWORD = $configuration.SIIP_DB_PASSWORD
    $env:SIIP_AI_URL = "http://127.0.0.1:$AiPort"
    $env:SIIP_AI_API_KEY = $internalKey
    $env:SIIP_AI_MODEL_SHA256 = $modelManifest.bundle_sha256
    $env:SIIP_AI_FORECAST_SHA256 = (Get-Content -LiteralPath (Join-Path $aiDirectory 'forecast/artifacts/manifest.json') -Raw | ConvertFrom-Json).sha256
    $env:SERVER_PORT = [string]$Port
    $env:SIIP_SIMULATION_PYTHON = Join-Path $projectRoot 'simulation-service/.venv/Scripts/python.exe'
    $env:SIIP_SIMULATION_BRIDGE = Join-Path $projectRoot 'simulation-service/bridge.py'
    $env:SIIP_SIMULATION_PROFILE = Join-Path $projectRoot 'simulation-service/config/pvdaq2107_candidate_v1.json'
    $env:SIIP_SIMULATION_PANEL_PROFILE = Join-Path $projectRoot 'simulation-service/config/pedagogical_9panels_v1.json'
    if (Test-Path -LiteralPath $env:SIIP_SIMULATION_PANEL_PROFILE) { $env:SIIP_SIMULATION_PANEL_PROFILE_SHA256 = (Get-FileHash -LiteralPath $env:SIIP_SIMULATION_PANEL_PROFILE -Algorithm SHA256).Hash.ToLowerInvariant() }
    if (Test-Path -LiteralPath $env:SIIP_SIMULATION_PROFILE) { $env:SIIP_SIMULATION_PROFILE_SHA256 = (Get-FileHash -LiteralPath $env:SIIP_SIMULATION_PROFILE -Algorithm SHA256).Hash.ToLowerInvariant() }
    & java -jar (Join-Path $projectRoot 'backend/target/siip-backend.jar') --spring.profiles.active=security-local
    if ($LASTEXITCODE -ne 0) { throw 'Arret du backend avec erreur.' }
} finally {
    foreach ($name in $names) { [Environment]::SetEnvironmentVariable($name,$previous[$name],'Process') }
}
