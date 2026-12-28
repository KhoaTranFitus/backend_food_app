param([ValidateSet('Check','Start','Stop')][string]$Action='Check',
      [ValidateSet('Light','Monitor','Full')][string]$Profile='Light')
& "$PSScriptRoot\phase3.ps1" -Entry observe.py -Arguments @($Action,$Profile)
