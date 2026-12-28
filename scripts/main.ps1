param(
  [ValidateSet('start','stop','status','healthy','partial','slow','quota','slow_chat')]
  [string]$Action='status'
)
$ErrorActionPreference='Stop'
$repo=Split-Path -Parent $PSScriptRoot
$main=@('compose','--env-file',"$repo/.env.example",'-p','foodapp-main','-f',"$repo/compose.main.yaml")
function Invoke-MainCompose {
  docker @main @args
  if ($LASTEXITCODE) { throw 'FoodApp main compose failed' }
}
switch ($Action) {
  'start' {
    Invoke-MainCompose build --provenance=false api
    Invoke-MainCompose up -d --wait --no-build --pull never
    $Action='healthy'
  }
  'stop' { Invoke-MainCompose stop; return }
  'status' { Invoke-MainCompose ps; return }
}
# No HTTP route can change fault mode. Only touch this project's private fixture.
$cid=Invoke-MainCompose ps -q fixture
if (!$cid -or $cid -notmatch '^[0-9a-f]{64}$') { throw 'Start foodapp-main first' }
$fixture=(docker inspect $cid | ConvertFrom-Json)[0]
if ($fixture.Config.Labels.'com.docker.compose.project' -ne 'foodapp-main' -or
    $fixture.Config.Labels.'com.docker.compose.service' -ne 'fixture' -or
    $fixture.Config.Image -ne 'foodapp-main:local') { throw 'Unexpected fixture' }
$health=Invoke-RestMethod -Uri 'http://127.0.0.1:15535/health/ready' -TimeoutSec 5
if ($health.mode -ne 'demo') { throw 'Demo required' }
docker exec $cid python -c "from pathlib import Path; import sys; Path('/tmp/mode').write_text(sys.argv[1])" $Action.ToLowerInvariant()
if ($LASTEXITCODE) { throw 'Could not switch fixture' }
Write-Output "foodapp-main $Action"
