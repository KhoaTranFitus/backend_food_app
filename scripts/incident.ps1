param([ValidateSet('All','TomTomPartial','Recover','EnablePartial')][string]$Scenario='TomTomPartial')
& "$PSScriptRoot\phase3.ps1" -Entry incident.py -Arguments @($Scenario)
