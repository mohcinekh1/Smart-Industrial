$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$pythonExe = Join-Path $projectRoot 'infrastructure/database/.venv/Scripts/python.exe'
$backendDir = Join-Path $projectRoot 'backend'
$databaseDir = Join-Path $projectRoot 'infrastructure/database'
if (!(Test-Path -LiteralPath $pythonExe)) { throw "Creer l'environnement Python de la base (voir infrastructure/database/README.md)." }

# Save and restore the caller's process environment. Do not print the password.
$names = @('SIIP_JDBC_URL', 'SIIP_API_JDBC_URL', 'SIIP_DB_USER', 'SIIP_DB_PASSWORD', 'SIIP_INTEGRATION_DB', 'SIIP_BACKEND_TEST_DB', 'SIIP_API_TEST_DB')
$previous = @{}
foreach ($name in $names) { $previous[$name] = [Environment]::GetEnvironmentVariable($name, 'Process') }
try {
    $configuration = Get-Content -LiteralPath (Join-Path $databaseDir '.env') -Raw | ConvertFrom-StringData
    if (!$configuration.SIIP_DB_PASSWORD) { throw 'SIIP_DB_PASSWORD absent dans infrastructure/database/.env.' }
    $dbName = 'siip_test_backend_' + [guid]::NewGuid().ToString('N').Substring(0, 12)
    $apiDbName = 'siip_test_api_' + [guid]::NewGuid().ToString('N').Substring(0, 12)
    Push-Location $projectRoot
    try {
        $env:SIIP_BACKEND_TEST_DB = $dbName
        $env:SIIP_API_TEST_DB = $apiDbName
        & $pythonExe -c "import os,sys; sys.path.insert(0,'infrastructure/database'); from db import create_test_database,migrate; names=[os.environ['SIIP_BACKEND_TEST_DB'],os.environ['SIIP_API_TEST_DB']]; [(create_test_database(n),migrate(n)) for n in names]; print('Bases de recette:',', '.join(names))"
        if ($LASTEXITCODE -ne 0) { throw 'Création ou migration de la base de recette échouée.' }
    } finally {
        Remove-Item Env:SIIP_BACKEND_TEST_DB -ErrorAction SilentlyContinue
        Remove-Item Env:SIIP_API_TEST_DB -ErrorAction SilentlyContinue
        Pop-Location
    }
    $port = if ($configuration.SIIP_DB_PORT) { $configuration.SIIP_DB_PORT } else { '5432' }
    $env:SIIP_JDBC_URL = "jdbc:postgresql://127.0.0.1:$port/$dbName"
    $env:SIIP_API_JDBC_URL = "jdbc:postgresql://127.0.0.1:$port/$apiDbName"
    $env:SIIP_DB_USER = 'siip_owner'
    $env:SIIP_DB_PASSWORD = $configuration.SIIP_DB_PASSWORD
    $env:SIIP_INTEGRATION_DB = 'true'
    Push-Location $backendDir
    try {
        # Several Spring test contexts share PostgreSQL (max_connections=40).
        & .\mvnw.cmd --batch-mode --no-transfer-progress '-Dspring.datasource.hikari.maximum-pool-size=3' '-Dspring.datasource.hikari.minimum-idle=1' clean verify
        if ($LASTEXITCODE -ne 0) { throw 'Échec de la recette backend.' }
    } finally { Pop-Location }
    Write-Host "Bases de recette conservées pour inspection : $dbName, $apiDbName"
} finally {
    foreach ($name in $names) { [Environment]::SetEnvironmentVariable($name, $previous[$name], 'Process') }
}
