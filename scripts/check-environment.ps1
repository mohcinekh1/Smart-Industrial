#Requires -Version 7.0
[CmdletBinding()]
param(
    [switch]$SmokeTest
)

$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$reportPath = Join-Path $projectRoot 'docs/architecture/environment.local.json'

function Invoke-ToolCheck {
    param(
        [string]$Name,
        [string]$Executable,
        [string[]]$Arguments,
        [int]$TimeoutSeconds = 12
    )

    $command = Get-Command $Executable -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $command) {
        return [pscustomobject]@{ name = $Name; status = 'MISSING'; output = ''; exitCode = $null }
    }

    $info = [System.Diagnostics.ProcessStartInfo]::new()
    $info.FileName = $command.Source
    $info.UseShellExecute = $false
    $info.CreateNoWindow = $true
    $info.RedirectStandardOutput = $true
    $info.RedirectStandardError = $true
    $info.WorkingDirectory = $projectRoot
    # npm.cmd passe par cmd.exe. Les paramètres sont des constantes du script.
    if ($command.Source.EndsWith('.cmd', [StringComparison]::OrdinalIgnoreCase)) {
        $info.FileName = $env:ComSpec
        $info.Arguments = '/d /s /c ""' + $command.Source + '" ' + ($Arguments -join ' ') + '"'
    }
    else {
        foreach ($argument in $Arguments) {
            $info.ArgumentList.Add($argument)
        }
    }

    $process = [System.Diagnostics.Process]::new()
    $process.StartInfo = $info
    try {
        [void]$process.Start()
        $stdout = $process.StandardOutput.ReadToEndAsync()
        $stderr = $process.StandardError.ReadToEndAsync()
        if (-not $process.WaitForExit($TimeoutSeconds * 1000)) {
            $process.Kill($true)
            $process.WaitForExit()
            return [pscustomobject]@{ name = $Name; status = 'TIMEOUT'; output = 'Délai dépassé'; exitCode = $null }
        }
        $output = ($stdout.GetAwaiter().GetResult() + $stderr.GetAwaiter().GetResult()).Trim()
        $status = if ($process.ExitCode -eq 0) { 'OK' } else { 'ERROR' }
        return [pscustomobject]@{ name = $Name; status = $status; output = $output; exitCode = $process.ExitCode }
    }
    catch {
        return [pscustomobject]@{ name = $Name; status = 'ERROR'; output = $_.Exception.Message; exitCode = $null }
    }
    finally {
        $process.Dispose()
    }
}

$checks = @(
    Invoke-ToolCheck -Name 'Git' -Executable 'git.exe' -Arguments @('--version')
    Invoke-ToolCheck -Name 'Node' -Executable 'node.exe' -Arguments @('--version')
    Invoke-ToolCheck -Name 'npm' -Executable 'npm.cmd' -Arguments @('--version')
    Invoke-ToolCheck -Name 'Java' -Executable 'java.exe' -Arguments @('-version')
    Invoke-ToolCheck -Name 'Java compiler' -Executable 'javac.exe' -Arguments @('-version')
    Invoke-ToolCheck -Name 'Python' -Executable 'python.exe' -Arguments @('--version')
    Invoke-ToolCheck -Name 'Maven' -Executable 'mvn.cmd' -Arguments @('--version')
    Invoke-ToolCheck -Name 'Docker CLI' -Executable 'docker.exe' -Arguments @('--version')
    Invoke-ToolCheck -Name 'Docker Compose' -Executable 'docker.exe' -Arguments @('compose', 'version')
    Invoke-ToolCheck -Name 'Docker engine' -Executable 'docker.exe' -Arguments @('info', '--format', '{{.ServerVersion}}')
)

$smokeChecks = @()
if ($SmokeTest) {
    $smokeChecks += Invoke-ToolCheck -Name 'Node HTTP' -Executable 'node.exe' -Arguments @(
        (Join-Path $PSScriptRoot 'check-node-http.mjs')
    )
    $smokeChecks += Invoke-ToolCheck -Name 'Python execution' -Executable 'python.exe' -Arguments @(
        '-c', 'import json, sys; assert sys.version_info >= (3, 13); print(json.dumps({"python": sys.version.split()[0], "result": "PASS"}))'
    )

    $tempBase = [IO.Path]::GetFullPath([IO.Path]::GetTempPath())
    $testDirectory = Join-Path $tempBase ('siip-runtimes-' + [guid]::NewGuid().ToString('N'))
    [void](New-Item -ItemType Directory -Path $testDirectory)
    try {
        $javaFile = Join-Path $testDirectory 'RuntimeCheck.java'
        @'
class RuntimeCheck {
    public static void main(String[] args) {
        System.out.println("Java " + Runtime.version() + " execution PASS");
    }
}
'@ | Set-Content -LiteralPath $javaFile -Encoding utf8
        $compilation = Invoke-ToolCheck -Name 'Java compilation' -Executable 'javac.exe' -Arguments @(
            '-d', $testDirectory, $javaFile
        ) -TimeoutSeconds 30
        $smokeChecks += $compilation
        if ($compilation.status -eq 'OK') {
            $smokeChecks += Invoke-ToolCheck -Name 'Java execution' -Executable 'java.exe' -Arguments @(
                '-cp', $testDirectory, 'RuntimeCheck'
            )
        }
        else {
            $smokeChecks += [pscustomobject]@{
                name = 'Java execution'
                status = 'SKIPPED'
                output = 'Compilation requise'
                exitCode = $null
            }
        }
    }
    finally {
        $resolvedTestDirectory = (Resolve-Path -LiteralPath $testDirectory).Path
        $allowedPrefix = $tempBase.TrimEnd([IO.Path]::DirectorySeparatorChar) + [IO.Path]::DirectorySeparatorChar
        if (-not $resolvedTestDirectory.StartsWith($allowedPrefix, [StringComparison]::OrdinalIgnoreCase)) {
            throw 'Répertoire de test hors de la racine temporaire autorisée'
        }
        Remove-Item -LiteralPath $resolvedTestDirectory -Recurse -Force
    }
}

$memory = [ordered]@{ status = 'UNAVAILABLE'; totalGiB = $null; freeGiB = $null }
try {
    $os = Get-CimInstance Win32_OperatingSystem -OperationTimeoutSec 5
    $memory.status = 'OK'
    $memory.totalGiB = [Math]::Round($os.TotalVisibleMemorySize / 1MB, 2)
    $memory.freeGiB = [Math]::Round($os.FreePhysicalMemory / 1MB, 2)
}
catch {
    $memory.status = 'UNAVAILABLE'
}

$ports = @()
try {
    $listeners = [System.Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners()
    $services = [ordered]@{ frontend = 5173; backend = 8080; ai = 8000; postgres = 5432; mqtt = 1883 }
    foreach ($service in $services.GetEnumerator()) {
        $occupied = @($listeners | Where-Object Port -eq $service.Value).Count -gt 0
        $ports += [pscustomobject]@{
            service = $service.Key
            port = $service.Value
            status = if ($occupied) { 'LISTENING' } else { 'NO_LISTENER_OBSERVED' }
        }
    }
}
catch {
    $ports = @([pscustomobject]@{ service = 'all'; port = $null; status = 'UNAVAILABLE' })
}

$drive = Get-PSDrive -Name ([IO.Path]::GetPathRoot($projectRoot).TrimEnd(':\'))
$report = [ordered]@{
    schemaVersion = 1
    observedAtUtc = [datetime]::UtcNow.ToString('o')
    powershell = $PSVersionTable.PSVersion.ToString()
    os = [Environment]::OSVersion.VersionString
    architecture = [System.Runtime.InteropServices.RuntimeInformation]::OSArchitecture.ToString()
    logicalProcessors = [Environment]::ProcessorCount
    memory = $memory
    diskFreeGiB = [Math]::Round($drive.Free / 1GB, 2)
    tools = $checks
    smokeTests = $smokeChecks
    ports = $ports
}

$report | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath $reportPath -Encoding utf8
$checks | Select-Object name, status, @{ Name = 'versionOrIssue'; Expression = { ($_.output -split '\r?\n')[0] } } | Format-Table -AutoSize
if ($SmokeTest) {
    $smokeChecks | Select-Object name, status, output | Format-Table -AutoSize
}
Write-Output "Rapport local enregistré dans $reportPath"
if (@($smokeChecks | Where-Object status -ne 'OK').Count -gt 0) {
    exit 1
}
