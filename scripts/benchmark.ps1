param([ValidateSet('TomTomSlow')][string]$Scenario='TomTomSlow',
      [ValidateRange(1,10)][int]$Runs=3,[ValidateRange(1,100)][int]$Requests=30,
      [ValidateSet('before','after')][string]$Arm='after')
& "$PSScriptRoot\phase3.ps1" -Entry benchmark.py -Arguments @($Arm,'--runs',"$Runs",'--requests',"$Requests")
