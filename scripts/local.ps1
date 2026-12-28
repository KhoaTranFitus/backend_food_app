param(
    [ValidateSet('start','status','stop','check','restart')]
    [string]$Action='status',
    [string]$Python='python',
    [string]$RoadsDirectory=$env:FOODAPP_ROADS
)
# PowerShell 7. Only control the isolated foodapp-36 Compose project.
$ErrorActionPreference='Stop'
$repo=Split-Path -Parent $PSScriptRoot
$opts=@('compose','--env-file',"$repo/.env.example",'-f',"$repo/compose.local.yaml",'-p','foodapp-36')
# Opt in to local routing only with a prepared data directory.
if ($RoadsDirectory) {
    $env:FOODAPP_ROADS=(Resolve-Path -LiteralPath $RoadsDirectory).Path
    foreach ($part in @("mldgr","partition","cell_metrics","properties")) {
        if (!(Test-Path -LiteralPath "$env:FOODAPP_ROADS/Saigon.osrm.$part" -PathType Leaf)) {
            throw "Missing OSRM data. Run scripts/prepare-roads.ps1 first."
        }
    }
    $opts+=@('-f',"$repo/compose.roads.yaml")
}
function Invoke-LocalFoodCompose {
    docker @opts @args
    if ($LASTEXITCODE) { throw "FoodApp local Compose failed" }
}
function Confirm-LocalFoodService {
    $health=Invoke-RestMethod -Uri 'http://127.0.0.1:15536/health/ready' -TimeoutSec 8
    if ($health.mode -ne 'local' -or $health.status -ne 'ready') {
        throw 'Expected foodapp-36 in local mode'
    }
    Write-Output 'FoodApp local 15536 ready. Mailpit http://127.0.0.1:18036'
}
function Stop-LocalFoodServices {
    # A normal stop gives the emulator time to export Auth and RTDB together.
    Invoke-LocalFoodCompose stop api
    if ($RoadsDirectory) { Invoke-LocalFoodCompose stop roads }
    Invoke-LocalFoodCompose stop firebase
    Invoke-LocalFoodCompose stop mailpit
    Invoke-LocalFoodCompose logs --tail 14 firebase | Select-String 'export|Export|Error'
}
switch ($Action) {
    'status' { Invoke-LocalFoodCompose ps; return }
    'stop' { Stop-LocalFoodServices; return }
    'check' {
        Confirm-LocalFoodService
        & $Python -B "$PSScriptRoot/check_local.py"
        if ($LASTEXITCODE) { throw 'FoodApp check failed' }
        if ($RoadsDirectory) {
            & $Python -B "$PSScriptRoot/check_local_roads.py"
            if ($LASTEXITCODE) { throw 'FoodApp road test failed' }
        }
        return
    }
    'restart' { Stop-LocalFoodServices }
    'start' {
        foreach ($file in @('restaurants','menus','categories')) {
            if (!(Test-Path -LiteralPath "$repo/data/$file.json" -PathType Leaf)) {
                throw "Missing read-only catalog file $file.json"
            }
        }
        Invoke-LocalFoodCompose build --provenance=false firebase api
        Invoke-LocalFoodCompose pull mailpit
    }
}
Invoke-LocalFoodCompose up -d --no-build --pull never --wait --wait-timeout 120
Confirm-LocalFoodService
