param([string]$ComposeProject = 'siip', [string]$EnvFile = '.env')
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
if (-not (Test-Path -LiteralPath $EnvFile)) { throw 'Configuration .env absente.' }
$container = & docker compose --env-file $EnvFile -p $ComposeProject ps -q database
if ($LASTEXITCODE -ne 0 -or -not $container) { throw 'Base Docker non demarree.' }
$folder = Join-Path (Get-Location) '.local/backups'
New-Item -ItemType Directory -Path $folder -Force | Out-Null
$name = 'siip_' + (Get-Date -Format 'yyyyMMdd_HHmmss') + '_' + [Guid]::NewGuid().ToString('N').Substring(0,8) + '.dump'
$file = Join-Path $folder $name
& docker exec $container pg_dump -U siip_owner -d siip -Fc -f ('/tmp/' + $name)
if ($LASTEXITCODE -ne 0) { throw 'Echec pg_dump.' }
& docker cp ($container + ':/tmp/' + $name) $file
if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $file)) { throw 'Echec de copie de sauvegarde.' }
& docker exec $container rm ('/tmp/' + $name)
Write-Host ('Sauvegarde : ' + $file)
Write-Host ('SHA256 : ' + (Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash)
