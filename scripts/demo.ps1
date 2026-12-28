[CmdletBinding()]
param(
    [ValidateSet('Python','Docker')] [string] $Engine = 'Python',
    [ValidateSet('Start','Stop','Check')] [string] $Action = 'Start',
    [ValidateRange(1,65535)] [int] $Port = 5000,
    [string] $BindAddress = '127.0.0.1',
    [string] $LocalRoot
)
$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
$address = [ipaddress]::Parse($BindAddress)
if ($address.ToString() -ne $BindAddress -or
    $BindAddress -notmatch '^(127\.0\.0\.1$|10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.)') {
    throw 'Bind only to loopback or a private IPv4 address of this machine.'
}
if (-not $LocalRoot) {
    if ($repo -like 'D:\24C02\*') { $LocalRoot = 'D:\24C02\FoodApp-local' }
    else { $LocalRoot = Join-Path $repo '.demo-local' }
}
$variables = @('TEMP','TMP','PIP_CACHE_DIR','PIP_DISABLE_PIP_VERSION_CHECK','FOODAPP_MODE','FOODAPP_HOST','FOODAPP_PORT','PYTHONUTF8')
$old = @{}
foreach ($key in $variables) { $old[$key] = [Environment]::GetEnvironmentVariable($key) }
Push-Location $repo
try {
    $env:FOODAPP_MODE = 'demo'
    $env:FOODAPP_HOST = $BindAddress
    $env:FOODAPP_PORT = "$Port"
    $env:PYTHONUTF8 = '1'
    $env:PIP_DISABLE_PIP_VERSION_CHECK = '1'
    $env:PIP_CACHE_DIR = Join-Path $LocalRoot 'pip-cache'
    $env:TEMP = Join-Path $LocalRoot 'temp'
    $env:TMP = $env:TEMP
    New-Item -ItemType Directory -Force -Path $env:TEMP | Out-Null
    if ($Engine -eq 'Docker') {
        $argsCompose = @('compose','--env-file','.env.example','-f','compose.yaml')
        switch ($Action) {
            'Stop'  { docker @argsCompose down }
            'Check' { docker @argsCompose config --quiet }
            'Start' { docker @argsCompose up -d --build --wait --wait-timeout 60 }
        }
        if ($LASTEXITCODE) { throw 'Docker Compose failed. Check scripts/doctor.ps1.' }
        if ($Action -ne 'Start') { return }
    } else {
        if ($Action -eq 'Stop') { throw 'Use Ctrl+C in the Python server terminal.' }
        $venv = Join-Path $LocalRoot 'demo-venv'
        $python = Join-Path $venv 'Scripts/python.exe'
        if (-not (Test-Path -LiteralPath $python)) {
            python -m venv $venv
            if ($LASTEXITCODE) { throw 'Cannot create the demo venv' }
        }
        $marker = Join-Path $venv '.foodapp-req'
        $hash = (Get-FileHash 'requirements-demo.txt').Hash
        if (-not (Test-Path $marker) -or (Get-Content $marker -Raw).Trim() -ne $hash) {
            & $python -m pip install -r requirements-demo.txt
            if ($LASTEXITCODE) { throw 'Cannot install demo dependencies' }
            Set-Content -LiteralPath $marker -Value $hash
        }
        if ($Action -eq 'Check') {
            & $python -B -m scripts.check_demo
            if ($LASTEXITCODE) { throw 'Demo acceptance checks failed' }
            return
        }
    }
    $url = "http://$($BindAddress):$Port/health/ready"
    Write-Host "FoodApp demo readiness at $url"
    if ($Engine -eq 'Python') {
        & $python -B App.py
        if ($LASTEXITCODE) { throw 'Python demo stopped with an error' }
    } else {
        Invoke-RestMethod -Uri $url -TimeoutSec 5
    }
} finally {
    Pop-Location
    foreach ($key in $variables) { [Environment]::SetEnvironmentVariable($key, $old[$key]) }
}
