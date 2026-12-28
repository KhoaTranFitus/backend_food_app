param([string]$FrontendPath=(Join-Path $PSScriptRoot '..\..\frontend_food_app'))
$ErrorActionPreference='Stop'
$frontend=(Resolve-Path -LiteralPath $FrontendPath).Path
& "$PSScriptRoot\phase2.ps1" -Entry verify.py -Arguments @('--frontend',$frontend)
