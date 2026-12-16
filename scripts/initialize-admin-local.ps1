param(
    [ValidatePattern('^(siip|siip_test_[a-z0-9_]{1,45})$')]
    [string]$Database = 'siip_test_pvdaq_2bcb0ba943ac'
)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$configuration = Get-Content -LiteralPath (Join-Path $projectRoot 'infrastructure/database/.env') -Raw | ConvertFrom-StringData
$names = @('SIIP_JDBC_URL','SIIP_DB_USER','SIIP_DB_PASSWORD')
$previous = @{}
foreach ($name in $names) { $previous[$name] = [Environment]::GetEnvironmentVariable($name,'Process') }
try {
    $port = if ($configuration.SIIP_DB_PORT) { $configuration.SIIP_DB_PORT } else { '5432' }
    $env:SIIP_JDBC_URL = "jdbc:postgresql://127.0.0.1:$port/$Database"
    $env:SIIP_DB_USER = 'siip_owner'
    $env:SIIP_DB_PASSWORD = $configuration.SIIP_DB_PASSWORD
    Write-Host 'Initialisation locale du premier administrateur, sans attribution automatique aux installations.'
    Write-Host 'Choisir les identifiants dans ce terminal privé. Ne pas les envoyer dans le chat.'
    & java -jar (Join-Path $projectRoot 'backend/target/siip-backend.jar') --spring.profiles.active=bootstrap-local --spring.main.web-application-type=none
    if ($LASTEXITCODE -ne 0) { throw 'Initialisation non terminée. Aucun compte existant ne doit être écrasé.' }
} finally {
    foreach ($name in $names) { [Environment]::SetEnvironmentVariable($name,$previous[$name],'Process') }
}
