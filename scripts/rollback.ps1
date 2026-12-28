param([Parameter(Mandatory)][switch]$Previous)
$ErrorActionPreference='Stop'
if (!$Previous){throw 'Specify -Previous'}
& "$PSScriptRoot\phase2.ps1" -Entry deploy.py -Arguments @('Rollback')
