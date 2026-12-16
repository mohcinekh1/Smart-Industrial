$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$names = @('VITE_SIIP_WORKSPACE','SIIP_BACKEND_PORT')
$previous = @{}
foreach ($name in $names) { $previous[$name] = [Environment]::GetEnvironmentVariable($name,'Process') }
try {
    $env:VITE_SIIP_WORKSPACE = 'demonstration'
    $env:SIIP_BACKEND_PORT = '8082'
    Push-Location (Join-Path $projectRoot 'frontend')
    try { & npm.cmd run build; if ($LASTEXITCODE -ne 0) { throw 'La compilation de l interface a echoue.' } }
    finally { Pop-Location }
    $indexFile = Join-Path $projectRoot 'frontend/dist/index.html'
    [pscustomobject]@{workspace='demonstration';backendPort=8082;indexSha256=(Get-FileHash -LiteralPath $indexFile -Algorithm SHA256).Hash.ToLowerInvariant()} | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $projectRoot 'frontend/dist/siip-build.json') -Encoding UTF8
} finally {
    foreach ($name in $names) { [Environment]::SetEnvironmentVariable($name,$previous[$name],'Process') }
}
