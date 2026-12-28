# Read-only checks. No services are started and no credentials are read.
$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
$drives = Get-PSDrive -PSProvider FileSystem | Where-Object { $_.Name -in @('C', 'D') }
foreach ($disk in $drives) {
    Write-Host ("{0}: {1:N0} MiB free" -f $disk.Name, ($disk.Free / 1MB))
    if ($disk.Free -lt 1GB) { Write-Warning "Low disk space on $($disk.Name). Check Docker storage before building." }
}
if (Get-Command Get-CimInstance -ErrorAction SilentlyContinue) {
    $os = Get-CimInstance Win32_OperatingSystem -ErrorAction SilentlyContinue
    if ($os) { Write-Host ("Available RAM: {0:N0} MiB" -f ($os.FreePhysicalMemory / 1024)) }
}
foreach ($tool in @('python', 'node', 'npm', 'docker')) {
    if (Get-Command $tool -ErrorAction SilentlyContinue) { & $tool --version }
    else { Write-Warning "$tool unavailable" }
}
if (Get-Command docker -ErrorAction SilentlyContinue) {
    docker compose version
    docker compose --env-file (Join-Path $repo '.env.example') -f (Join-Path $repo 'compose.yaml') config --quiet
    if ($LASTEXITCODE) { throw 'Invalid compose configuration' }
    docker info --format '{{.ServerVersion}}' 2>$null
    if ($LASTEXITCODE) { Write-Warning 'Docker daemon unavailable. Use the Python demo.' }
}
if (-not (Test-Path (Join-Path $repo 'demo/places.json'))) { throw 'Missing demo fixture' }
Write-Host 'Fixture found. Run scripts/demo.ps1 for the loopback-only Python demo.'
