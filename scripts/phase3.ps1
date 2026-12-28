param([string]$Entry,[string[]]$Arguments)
$ErrorActionPreference='Stop'
$old=$env:FOODAPP_WORK
try {
    $repo=Split-Path -Parent $PSScriptRoot
    if ($env:FOODAPP_P3_WORK) { $env:FOODAPP_WORK=$env:FOODAPP_P3_WORK }
    elseif ($repo -like 'D:\24C02\*') { $env:FOODAPP_WORK='D:\24C02\FoodApp-local\phase-3' }
    else { $env:FOODAPP_WORK=Join-Path $repo '.phase3' }
    & "$PSScriptRoot\phase2.ps1" -Entry $Entry -Arguments $Arguments
} finally { $env:FOODAPP_WORK=$old }
