param([Parameter(Mandatory)][string]$Entry, [string[]]$Arguments)
$ErrorActionPreference='Stop'
$repo=Split-Path -Parent $PSScriptRoot
$work=$env:FOODAPP_WORK
if (!$work) {
    if ($repo -like 'D:\24C02\*') { $work='D:\24C02\FoodApp-local\phase-2' }
    else { $work=Join-Path $repo '.phase2' }
}
$work=[IO.Path]::GetFullPath($work)
$py=Join-Path $work 'venv\Scripts\python.exe'
if (!(Test-Path -LiteralPath $py)) { $py=(Get-Command python -CommandType Application | Select-Object -First 1).Source }
$vars=@('PATH','FOODAPP_WORK','TRIVY_DISABLE_TELEMETRY','GIT_OPTIONAL_LOCKS','PYTHONUTF8','TEMP','TMP','npm_config_cache','npm_config_prefer_offline')
$before=@{}
foreach ($key in $vars) {$before[$key]=[Environment]::GetEnvironmentVariable($key,'Process')}
try {
    $env:FOODAPP_WORK=$work
    $env:Path=(Join-Path $work 'tools')+[IO.Path]::PathSeparator+$env:Path
    $env:TRIVY_DISABLE_TELEMETRY='true'
    $env:PYTHONUTF8='1'
    $env:GIT_OPTIONAL_LOCKS='0'
    if ($work -like 'D:\24C02\FoodApp-local\*'){
        $env:TEMP='D:\24C02\FoodApp-local\temp'
        [IO.Directory]::CreateDirectory($env:TEMP) | Out-Null
        $env:TMP=$env:TEMP
        $env:npm_config_cache='D:\24C02\FoodApp-local\npm-cache'
        $env:npm_config_prefer_offline='true'
    }
    & $py -B -u (Join-Path $PSScriptRoot $Entry) @Arguments
    if($LASTEXITCODE){throw "FoodApp check failed ($LASTEXITCODE)"}
} finally {
    foreach ($key in $vars){[Environment]::SetEnvironmentVariable($key,$before[$key],'Process')}
}
