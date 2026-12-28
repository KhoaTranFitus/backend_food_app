# PowerShell 7. Build the Saigon extract in a new directory outside the repository.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Directory
)
$ErrorActionPreference='Stop'
$repo=(Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
if (!( [IO.Path]::IsPathFullyQualified($Directory) )) {throw 'Choose an absolute road directory'}
$roads=[IO.Path]::GetFullPath($Directory)
if ($roads.StartsWith($repo,[StringComparison]::OrdinalIgnoreCase) -or (Test-Path -LiteralPath $roads)) {
    throw 'Choose a fresh location outside the source tree. Keep any existing map intact.'
}
$drive=[IO.DriveInfo]::new([IO.Path]::GetPathRoot($roads))
if ($drive.AvailableFreeSpace -lt 2GB){throw 'Review free space on the data drive'}
$img='ghcr.io/project-osrm/osrm-backend@sha256:e1929ae2818226284d7ef007329098a30851c11528ab3712bc9c8d68da78278b'
docker pull $img
if ($LASTEXITCODE){throw 'OSRM image pull failed'}
if(!(Test-Path -LiteralPath $roads)){ New-Item -ItemType Directory -Path $roads | Out-Null }
if((Get-Item -LiteralPath $roads).LinkType){throw 'Invalid map location'}

$address='https://download.bbbike.org/osm/bbbike/Saigon'
$check=(Invoke-WebRequest -Uri "$address/CHECKSUM.txt" -TimeoutSec 16 -UseBasicParsing).Content
if ($check -is [byte[]]) {$check=[Text.Encoding]::UTF8.GetString($check)}
$match=[regex]::Match($check,'(?mi)^([a-f0-9]{32})\s+\*?Saigon\.osm\.pbf\s*$')
if(!$match.Success){throw 'Check map checksum format'}
$file=Join-Path $roads 'Saigon.osm.pbf'
if(!(Test-Path -LiteralPath $file)){Invoke-WebRequest -Uri "$address/Saigon.osm.pbf" -OutFile $file -TimeoutSec 100 -UseBasicParsing}
if ((Get-FileHash -Algorithm MD5 -LiteralPath $file).Hash -ne $match.Groups[1].Value){throw 'Map checksum mismatch'}
"OSM data verified: $((Get-Item -LiteralPath $file).Length)"
Get-FileHash -LiteralPath $file -Algorithm SHA256 | Select-Object -ExpandProperty Hash
$osmArgs=@('run','--rm','--network','none','--pull','never','--cap-drop','ALL','--security-opt','no-new-privileges','--memory','1650m','--cpus','2','--mount',"type=bind,source=$roads,target=/data",$img)
if(!(Test-Path -LiteralPath "$roads\Saigon.osm.pbf") -or (Get-Item -LiteralPath $roads).LinkType){throw 'Verify roads path'}
$profile=(docker run --network none --rm --pull never --cap-drop ALL --read-only $img cat /opt/car.lua) -join [char]10
$pattern="(?m)^(\s*weight_name\s*=\s*)'routability',"
if($LASTEXITCODE -or [regex]::Matches($profile,$pattern).Count -ne 1){throw 'Profile check'}
$profile=[regex]::Replace($profile,$pattern,"    weight_name = 'distance',")
$profile="package.path = '/opt/?.lua;' .. package.path"+[char]10+$profile
[IO.File]::WriteAllText("$roads\distance.lua",$profile,[Text.UTF8Encoding]::new($false))
docker @osmArgs osrm-extract -t 2 -p /data/distance.lua /data/Saigon.osm.pbf *> "$roads\extract.log"
if($LASTEXITCODE){Get-Content "$roads\extract.log" -Tail 12; throw 'OSRM extract'}
Get-Content "$roads\extract.log" -Tail 3
docker @osmArgs osrm-partition -t 2 /data/Saigon.osrm *> "$roads\partition.log"
if($LASTEXITCODE){Get-Content "$roads\partition.log" -Tail 5; throw 'OSRM partition'}
docker @osmArgs osrm-customize -t 2 /data/Saigon.osrm *> "$roads\customize.log"
if($LASTEXITCODE){Get-Content "$roads\customize.log" -Tail 5; throw 'OSRM customize'}
"Local road files MiB $([math]::Ceiling((Get-ChildItem $roads -File|Measure-Object Length -Sum).Sum/1MB))"
Write-Output "Prepared OSRM data in $roads. Use scripts/local.ps1 start -RoadsDirectory with this path."
