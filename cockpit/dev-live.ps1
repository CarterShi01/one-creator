param(
    [int]$WebPort = 5203,
    [int]$PanelPort = 8787,
    [string]$CockpitBackendUrl = 'http://127.0.0.1:8948'
)

$ErrorActionPreference = 'Stop'
$repo = $PSScriptRoot
$panelDir = Join-Path $repo 'panel'
$webDir = Join-Path $repo 'web'
$panelProcess = $null
$token = $null

function Assert-PortFree([int]$Port) {
    $listener = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($listener) {
        throw "Port $Port is already in use by PID $($listener.OwningProcess)."
    }
}

function Read-AdmissionToken {
    Add-Type -AssemblyName System.Windows.Forms
    Add-Type -AssemblyName System.Drawing
    [Windows.Forms.Application]::EnableVisualStyles()

    $form = New-Object Windows.Forms.Form
    $form.Text = 'OC Cockpit LIVE - Admission Token'
    $form.StartPosition = 'CenterScreen'
    $form.ClientSize = New-Object Drawing.Size(640, 220)
    $form.FormBorderStyle = 'FixedDialog'
    $form.MaximizeBox = $false
    $form.MinimizeBox = $false
    $form.TopMost = $true

    $heading = New-Object Windows.Forms.Label
    $heading.Text = 'LIVE DATA: reads and writes affect the online OC system'
    $heading.AutoSize = $true
    $heading.Font = New-Object Drawing.Font('Segoe UI', 11, [Drawing.FontStyle]::Bold)
    $heading.ForeColor = [Drawing.Color]::DarkRed
    $heading.Location = New-Object Drawing.Point(20, 18)
    $form.Controls.Add($heading)

    $hint = New-Object Windows.Forms.Label
    $hint.Text = 'Paste the raw output from admission.py generate. The token stays in process memory.'
    $hint.AutoSize = $true
    $hint.Location = New-Object Drawing.Point(20, 53)
    $form.Controls.Add($hint)

    $textBox = New-Object Windows.Forms.TextBox
    $textBox.Location = New-Object Drawing.Point(20, 84)
    $textBox.Size = New-Object Drawing.Size(600, 27)
    $textBox.UseSystemPasswordChar = $true
    $textBox.Font = New-Object Drawing.Font('Consolas', 11)
    $form.Controls.Add($textBox)

    $paste = New-Object Windows.Forms.Button
    $paste.Text = 'Paste from clipboard'
    $paste.Location = New-Object Drawing.Point(20, 139)
    $paste.Size = New-Object Drawing.Size(165, 36)
    $paste.Add_Click({
        if ([Windows.Forms.Clipboard]::ContainsText()) {
            $textBox.Text = [Windows.Forms.Clipboard]::GetText().Trim()
            $textBox.SelectionStart = $textBox.Text.Length
            $textBox.Focus()
        }
    })
    $form.Controls.Add($paste)

    $cancel = New-Object Windows.Forms.Button
    $cancel.Text = 'Cancel'
    $cancel.Location = New-Object Drawing.Point(426, 139)
    $cancel.Size = New-Object Drawing.Size(90, 36)
    $cancel.DialogResult = [Windows.Forms.DialogResult]::Cancel
    $form.Controls.Add($cancel)

    $connect = New-Object Windows.Forms.Button
    $connect.Text = 'Connect LIVE'
    $connect.Location = New-Object Drawing.Point(528, 139)
    $connect.Size = New-Object Drawing.Size(92, 36)
    $connect.Add_Click({
        $candidate = $textBox.Text.Trim()
        if ($candidate -notmatch '^[A-Za-z0-9_-]{20,256}$') {
            [void][Windows.Forms.MessageBox]::Show(
                $form,
                'Invalid token shape. Paste only the raw token, without a label or quotes.',
                'Token not accepted',
                [Windows.Forms.MessageBoxButtons]::OK,
                [Windows.Forms.MessageBoxIcon]::Warning
            )
            $textBox.SelectAll()
            $textBox.Focus()
            return
        }
        $form.Tag = $candidate
        $form.DialogResult = [Windows.Forms.DialogResult]::OK
        $form.Close()
    })
    $form.Controls.Add($connect)

    $form.AcceptButton = $connect
    $form.CancelButton = $cancel
    $form.Add_Shown({ $textBox.Focus() })
    $result = $form.ShowDialog()
    if ($result -ne [Windows.Forms.DialogResult]::OK) {
        $form.Dispose()
        return $null
    }
    $value = [string]$form.Tag
    $form.Dispose()
    return $value
}

try {
    Assert-PortFree $PanelPort
    Assert-PortFree $WebPort

    $token = Read-AdmissionToken
    if ([string]::IsNullOrWhiteSpace($token)) {
        Write-Host 'Canceled. No live process was started.' -ForegroundColor Yellow
        exit 0
    }

    $env:OC_COCKPIT_BACKEND_URL = $CockpitBackendUrl.TrimEnd('/')
    $env:OC_COCKPIT_BACKEND_TOKEN = $token
    $env:OC_PANEL_HOST = '127.0.0.1'
    $env:OC_PANEL_PORT = [string]$PanelPort
    $env:OC_LOGIN_BYPASS = '1'

    Write-Host 'Checking the private Cockpit Backend token...' -ForegroundColor Cyan
    node -e "fetch(process.env.OC_COCKPIT_BACKEND_URL + '/v1/snapshot', {headers:{authorization:'Bearer ' + process.env.OC_COCKPIT_BACKEND_TOKEN}}).then(async r=>{if(!r.ok){console.error('Backend preflight HTTP ' + r.status);process.exit(2)};const body=await r.json();console.log('Backend preflight PASS, generated_at=' + (body.generated_at || 'unknown'))}).catch(e=>{console.error('Backend preflight failed: ' + (e.cause?.code || e.name));process.exit(3)})"
    if ($LASTEXITCODE -ne 0) {
        throw 'The token was rejected or the public Gateway is unreachable.'
    }

    if (-not (Test-Path (Join-Path $panelDir 'node_modules'))) {
        Push-Location $panelDir
        try { npm ci } finally { Pop-Location }
    }
    Push-Location $panelDir
    try {
        npm run build
        if ($LASTEXITCODE -ne 0) { throw 'Panel build failed.' }
    } finally {
        Pop-Location
    }

    $node = (Get-Command node -ErrorAction Stop).Source
    $panelProcess = Start-Process -FilePath $node -ArgumentList @('dist/panel/src/server.js') -WorkingDirectory $panelDir -NoNewWindow -PassThru

    if (-not (Test-Path (Join-Path $webDir 'node_modules'))) {
        Push-Location $webDir
        try { npm ci } finally { Pop-Location }
    }

    Remove-Item Env:VITE_OC_OFFLINE -ErrorAction SilentlyContinue
    $env:VITE_OC_LIVE = '1'
    $env:OC_API_ORIGIN = "http://127.0.0.1:$PanelPort"

    Write-Host ''
    Write-Host "LIVE OC Cockpit: http://127.0.0.1:$WebPort" -ForegroundColor Green
    Write-Host 'Reads and writes are real. Ctrl+C stops both local processes.' -ForegroundColor Yellow
    Write-Host ''

    Push-Location $webDir
    try {
        npm run dev:vite -- --host 127.0.0.1 --port $WebPort --strictPort
    } finally {
        Pop-Location
    }
} finally {
    if ($panelProcess -and -not $panelProcess.HasExited) {
        Stop-Process -Id $panelProcess.Id -Force -ErrorAction SilentlyContinue
    }
    Remove-Item Env:OC_COCKPIT_BACKEND_TOKEN -ErrorAction SilentlyContinue
    Remove-Item Env:OC_COCKPIT_BACKEND_URL -ErrorAction SilentlyContinue
    Remove-Item Env:OC_PANEL_HOST -ErrorAction SilentlyContinue
    Remove-Item Env:OC_PANEL_PORT -ErrorAction SilentlyContinue
    Remove-Item Env:OC_LOGIN_BYPASS -ErrorAction SilentlyContinue
    Remove-Item Env:VITE_OC_LIVE -ErrorAction SilentlyContinue
    Remove-Item Env:OC_API_ORIGIN -ErrorAction SilentlyContinue
    $token = $null
}
