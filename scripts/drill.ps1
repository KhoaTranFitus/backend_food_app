param([Parameter(Mandatory)][ValidateSet('NotReady','AfterSwitch','ContractMismatch')][string]$Scenario,
      [string]$FrontendPath=(Join-Path $PSScriptRoot '..\..\frontend_food_app'))
$ErrorActionPreference='Stop'
if ($Scenario -eq 'ContractMismatch'){
    $frontend=(Resolve-Path -LiteralPath $FrontendPath).Path
    & "$PSScriptRoot\phase2.ps1" -Entry verify.py -Arguments @('--frontend',$frontend,'--mismatch')
} else {
    & "$PSScriptRoot\phase2.ps1" -Entry deploy.py -Arguments @($Scenario)
}
