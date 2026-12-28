param([string]$Manifest)
$ErrorActionPreference='Stop'
$options=@('Release')
if ($Manifest) {$options+=@('--manifest',(Resolve-Path -LiteralPath $Manifest).Path)}
& "$PSScriptRoot\phase2.ps1" -Entry deploy.py -Arguments $options
