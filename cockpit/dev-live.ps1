param(
    [int]$WebPort = 5203,
    [int]$PanelPort = 8787,
    [Parameter(Mandatory = $true)]
    [string]$OcAppBaseUrl
)

$ErrorActionPreference = 'Stop'
$repo = $PSScriptRoot
$panelDir = Join-Path $repo 'panel'
$webDir = Join-Path $repo 'web'
$panelProcess = $null

function Assert-PortFree([int]$Port) {
    $listener = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($listener) { throw "Port $Port is already in use by PID $($listener.OwningProcess)." }
}

try {
    Assert-PortFree $PanelPort
    Assert-PortFree $WebPort

    $env:OC_APP_BASE_URL = $OcAppBaseUrl.TrimEnd('/')
    $env:OC_PANEL_HOST = '127.0.0.1'
    $env:OC_PANEL_PORT = [string]$PanelPort
    $env:OC_COOKIE_SECURE = '0'

    Write-Host 'Checking the OC App single facade...' -ForegroundColor Cyan
    node -e "fetch(process.env.OC_APP_BASE_URL + '/health/live').then(r=>{if(!r.ok)process.exit(2);console.log('OC App preflight PASS')}).catch(()=>process.exit(3))"
    if ($LASTEXITCODE -ne 0) { throw 'OC App is unreachable.' }

    if (-not (Test-Path (Join-Path $panelDir 'node_modules'))) {
        Push-Location $panelDir
        try { npm ci } finally { Pop-Location }
    }
    Push-Location $panelDir
    try { npm run build } finally { Pop-Location }

    $node = (Get-Command node -ErrorAction Stop).Source
    $panelProcess = Start-Process -FilePath $node -ArgumentList @('dist/panel/src/server.js') `
        -WorkingDirectory $panelDir -NoNewWindow -PassThru

    if (-not (Test-Path (Join-Path $webDir 'node_modules'))) {
        Push-Location $webDir
        try { npm ci } finally { Pop-Location }
    }
    Remove-Item Env:VITE_OC_OFFLINE -ErrorAction SilentlyContinue
    $env:VITE_OC_LIVE = '1'
    $env:OC_API_ORIGIN = "http://127.0.0.1:$PanelPort"

    Write-Host "LIVE OC Cockpit: http://127.0.0.1:$WebPort" -ForegroundColor Green
    Write-Host 'Use your normal OC Account login. Ctrl+C stops local processes.' -ForegroundColor Yellow
    Push-Location $webDir
    try { npm run dev:vite -- --host 127.0.0.1 --port $WebPort --strictPort } finally { Pop-Location }
} finally {
    if ($panelProcess -and -not $panelProcess.HasExited) {
        Stop-Process -Id $panelProcess.Id -Force -ErrorAction SilentlyContinue
    }
    foreach ($name in @('OC_APP_BASE_URL','OC_PANEL_HOST','OC_PANEL_PORT','OC_COOKIE_SECURE','VITE_OC_LIVE','OC_API_ORIGIN')) {
        Remove-Item "Env:$name" -ErrorAction SilentlyContinue
    }
}
