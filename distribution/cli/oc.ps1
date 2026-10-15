[CmdletBinding()]
param(
    [Parameter(Position = 0)]
    [string]$Command = "bootstrap",
    [Parameter(Position = 1, ValueFromRemainingArguments = $true)]
    [string[]]$CommandArgs = @()
)

# Windows facade for the existing WSL OC Client. It keeps credentials and the
# MCP process inside WSL while registering that bridge with desktop Claude.
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$script:OcBaseUrl = "__OC_APP_BASE_URL__"
$script:OcSourceUrl = "__OC_PS_SRC_URL__"
$script:BinHome = Join-Path $HOME ".oc\bin"
$script:InstalledScript = Join-Path $script:BinHome "oc.ps1"

function Write-Utf8File([string]$Path, [string]$Value) {
    $parent = Split-Path -Parent $Path
    if ($parent) { [IO.Directory]::CreateDirectory($parent) | Out-Null }
    $encoding = New-Object Text.UTF8Encoding -ArgumentList $false
    [IO.File]::WriteAllText($Path, $Value, $encoding)
}

function Install-OcWindowsFacade {
    [IO.Directory]::CreateDirectory($script:BinHome) | Out-Null
    $client = New-Object Net.WebClient
    try { $source = $client.DownloadString($script:OcSourceUrl) } finally { $client.Dispose() }
    if (-not $source.StartsWith("[CmdletBinding()]")) { throw "OC Windows launcher format is invalid" }
    Write-Utf8File $script:InstalledScript $source
    $cmd = "@echo off`r`npowershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File `"%~dp0oc.ps1`" %*`r`n"
    Write-Utf8File (Join-Path $script:BinHome "oc.cmd") $cmd
}

function Assert-WslReady {
    if (-not (Get-Command wsl.exe -ErrorAction SilentlyContinue)) {
        throw "未检测到 WSL。请先安装并启动一个 WSL 发行版。"
    }
    & wsl.exe -- bash -lc "command -v bash >/dev/null && command -v curl >/dev/null && command -v python3 >/dev/null"
    if ($LASTEXITCODE -ne 0) { throw "WSL 中需要 bash、curl 和 python3。" }
}

function Invoke-WslBash([string]$Script, [string[]]$Arguments = @()) {
    & wsl.exe -- bash -lc $Script "oc-windows" @Arguments
    if ($LASTEXITCODE -ne 0) { throw "WSL 中的 OC 操作失败，退出码 $LASTEXITCODE。" }
}

function Invoke-WslOc([string[]]$Arguments) {
    Invoke-WslBash 'exec "$HOME/.local/bin/oc" "$@"' $Arguments
}

function Install-ClaudeBridge {
    $configPath = Join-Path $HOME ".claude.json"
    $config = if (Test-Path $configPath) {
        Get-Content -Raw $configPath | ConvertFrom-Json
    } else {
        [PSCustomObject]@{}
    }
    $serversProperty = $config.PSObject.Properties["mcpServers"]
    if ($null -eq $serversProperty) {
        $config | Add-Member -MemberType NoteProperty -Name "mcpServers" -Value ([PSCustomObject]@{})
    } elseif ($null -eq $serversProperty.Value) {
        $serversProperty.Value = [PSCustomObject]@{}
    }
    $servers = $config.PSObject.Properties["mcpServers"].Value
    $prior = $servers.PSObject.Properties["oc-app"]
    if ($null -ne $prior) {
        $expectedCommand = [string]$prior.Value.command -eq "wsl.exe"
        $expectedArgs = [string[]]$prior.Value.args -contains 'exec "$HOME/.local/bin/oc" mcp proxy --hand claude-code'
        if (-not ($expectedCommand -and $expectedArgs)) {
            throw "Claude 已有一个非 OC 管理的 oc-app MCP 注册；已保留原配置。"
        }
    }
    $bridge = [PSCustomObject]@{
        type = "stdio"
        command = "wsl.exe"
        args = @(
            "--", "bash", "-lc",
            'exec "$HOME/.local/bin/oc" mcp proxy --hand claude-code'
        )
    }
    $servers | Add-Member -MemberType NoteProperty -Name "oc-app" -Value $bridge -Force
    $temporary = "$configPath.oc-new"
    Write-Utf8File $temporary (($config | ConvertTo-Json -Depth 50) + "`n")
    Move-Item -Force $temporary $configPath
}

function Test-ClaudeBridge {
    $configPath = Join-Path $HOME ".claude.json"
    if (-not (Test-Path $configPath)) { return $false }
    try {
        $config = Get-Content -Raw $configPath | ConvertFrom-Json
        $bridge = $config.mcpServers."oc-app"
        return ([string]$bridge.command -eq "wsl.exe" -and
            ([string[]]$bridge.args -contains 'exec "$HOME/.local/bin/oc" mcp proxy --hand claude-code'))
    } catch { return $false }
}

function Remove-ClaudeBridge {
    $configPath = Join-Path $HOME ".claude.json"
    if (-not (Test-ClaudeBridge)) { return }
    $config = Get-Content -Raw $configPath | ConvertFrom-Json
    $servers = $config.PSObject.Properties["mcpServers"].Value
    if ($null -eq $servers) { return }
    $prior = $servers.PSObject.Properties["oc-app"]
    if ($null -eq $prior -or [string]$prior.Value.command -ne "wsl.exe") { return }
    $servers.PSObject.Properties.Remove("oc-app")
    $temporary = "$configPath.oc-new"
    Write-Utf8File $temporary (($config | ConvertTo-Json -Depth 50) + "`n")
    Move-Item -Force $temporary $configPath
}

function Start-OcBootstrap {
    Assert-WslReady
    Install-OcWindowsFacade
    if ($script:OcBaseUrl.Contains("'")) { throw "OC public URL contains an unsupported character" }
    $install = "curl -fsSL '$($script:OcBaseUrl)/oc' | bash -s -- " + '"$@"'
    Invoke-WslBash $install @("--agent", "claude", "--defer-hand-adapter")
}

function Complete-OcBootstrap([string]$AuthorizationCode) {
    if ($AuthorizationCode -notmatch '^[A-Za-z0-9-]{4,64}$') {
        throw "用法：oc join <浏览器显示的一次性验证码>"
    }
    Assert-WslReady
    $code = $AuthorizationCode.ToUpperInvariant()
    Invoke-WslOc @("bootstrap", "--agent", "claude", "--defer-hand-adapter", "--code", $code)
    Install-ClaudeBridge
    Write-Host "✅ 当前 Windows 电脑上的 Claude 已接入 OC。"
    Write-Host "请在 VS Code 中新建一个 Claude 对话；OC 能力会通过 MCP 自动出现。"
}

# `irm <url> | iex` has no script path. Persist this small Windows facade so
# the Agent can finish the same flow after the browser returns a short code.
if (-not $PSCommandPath) {
    Install-OcWindowsFacade
    & $script:InstalledScript "bootstrap"
    return
}

switch ($Command.ToLowerInvariant()) {
    "bootstrap" { Start-OcBootstrap }
    "join" { Complete-OcBootstrap ([string]($CommandArgs | Select-Object -First 1)) }
    "sync" {
        Assert-WslReady
        Invoke-WslOc @("sync")
        Install-OcWindowsFacade
        Install-ClaudeBridge
        Write-Host "✅ WSL Client 与 Windows Claude adapter 已同步。"
    }
    "doctor" {
        Assert-WslReady
        Invoke-WslOc @("doctor")
        if (Test-ClaudeBridge) { Write-Host "  Windows Claude MCP 注册:✓" }
        else { throw "Windows Claude MCP 注册缺失或漂移；请运行 oc.cmd sync。" }
    }
    "leave" {
        Assert-WslReady
        $leaveArgs = @($CommandArgs)
        if (($leaveArgs -notcontains "--all") -and ($leaveArgs -notcontains "--hand")) {
            $leaveArgs += @("--hand", "cc")
        }
        Invoke-WslOc (@("leave") + $leaveArgs)
        if ($CommandArgs -contains "--yes") { Remove-ClaudeBridge }
    }
    default {
        Assert-WslReady
        Invoke-WslOc (@($Command) + $CommandArgs)
    }
}
