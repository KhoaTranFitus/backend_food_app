param([Parameter(Mandatory)][ValidatePattern('^[0-9a-f]{32}$')][string]$RequestId)
& "$PSScriptRoot\phase3.ps1" -Entry incident.py -Arguments @('Trace',$RequestId)
