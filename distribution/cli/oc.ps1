[CmdletBinding()]
param(
    [Parameter(Position = 0)]
    [string]$Command = "bootstrap",
    [Parameter(Position = 1, ValueFromRemainingArguments = $true)]
    [string[]]$CommandArgs = @()
)

# Windows facade for the existing WSL OC Client. Credentials and the MCP
# process stay in WSL; only the host Agent registration varies by adapter.
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$script:OcBaseUrl = "__OC_APP_BASE_URL__"
$script:OcSourceUrl = "__OC_PS_SRC_URL__"
$script:DefaultAgent = "__OC_DEFAULT_AGENT__"
$script:BinHome = Join-Path $HOME ".oc\bin"
$script:InstalledScript = Join-Path $script:BinHome "oc.ps1"

function Write-Utf8File([string]$Path, [string]$Value, [bool]$WithBom = $false) {
    $parent = Split-Path -Parent $Path
    if ($parent) { [IO.Directory]::CreateDirectory($parent) | Out-Null }
    $encoding = New-Object Text.UTF8Encoding -ArgumentList $WithBom
    [IO.File]::WriteAllText($Path, $Value, $encoding)
}

function Install-OcWindowsFacade {
    [IO.Directory]::CreateDirectory($script:BinHome) | Out-Null
    $client = New-Object Net.WebClient
    $client.Encoding = New-Object Text.UTF8Encoding -ArgumentList $false
    try { $source = $client.DownloadString($script:OcSourceUrl) } finally { $client.Dispose() }
    $source = $source.TrimStart([char]0xFEFF)
    if (-not $source.StartsWith("[CmdletBinding()]")) { throw "OC Windows launcher format is invalid" }
    # Windows PowerShell 5 interprets BOM-less scripts as ANSI.
    Write-Utf8File $script:InstalledScript $source $true
    $cmd = "@echo off`r`npowershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File `"%~dp0oc.ps1`" %*`r`n"
    Write-Utf8File (Join-Path $script:BinHome "oc.cmd") $cmd
}

function Assert-WslReady {
    if (-not (Get-Command wsl.exe -ErrorAction SilentlyContinue)) {
        throw "未检测到 WSL。请先安装并启动一个 WSL 发行版。"
    }
    & wsl.exe -e bash -lc "command -v bash >/dev/null && command -v curl >/dev/null && command -v python3 >/dev/null"
    if ($LASTEXITCODE -ne 0) { throw "WSL 中需要 bash、curl 和 python3。" }
}

function Invoke-WslBash([string]$Script, [string[]]$Arguments = @()) {
    # --exec bypasses WSL's default command path and makes bash the process
    # receiving -lc plus the positional bootstrap/join arguments used by "$@".
    & wsl.exe -e bash -lc $Script "oc-windows" @Arguments
    if ($LASTEXITCODE -ne 0) { throw "WSL 中的 OC 操作失败，退出码 $LASTEXITCODE。" }
}

function Invoke-WslOc([string[]]$Arguments) {
    Invoke-WslBash 'exec "$HOME/.local/bin/oc" "$@"' $Arguments
}

function ConvertTo-OcWslPath([string]$Path) {
    $previousEncoding = [Console]::OutputEncoding
    try {
        [Console]::OutputEncoding = New-Object Text.UTF8Encoding -ArgumentList $false
        $converted = (& wsl.exe --exec wslpath -a -u $Path | Out-String).Trim()
        if ($LASTEXITCODE -ne 0 -or -not $converted.StartsWith("/")) {
            throw "The owned OC product bridge cannot be addressed inside WSL."
        }
        return $converted
    } finally {
        [Console]::OutputEncoding = $previousEncoding
    }
}

function Invoke-ProductRpc([string]$BridgePath) {
    if (-not (Get-Command wsl.exe -ErrorAction SilentlyContinue)) {
        throw "The existing OC product bridge requires WSL."
    }
    & wsl.exe --exec python3 -c "import sys; raise SystemExit(sys.version_info < (3,10))"
    if ($LASTEXITCODE -ne 0) { throw "The existing WSL distribution requires Python 3.10 or newer for the owned OC bridge." }
    if (-not [IO.Path]::IsPathRooted($BridgePath) -or -not (Test-Path -LiteralPath $BridgePath -PathType Leaf)) {
        throw "The owned OC product bridge resource is unavailable."
    }
    $request = [Console]::In.ReadToEnd()
    if ([Text.Encoding]::UTF8.GetByteCount($request) -gt 65536) {
        throw "OC product request exceeded its size limit."
    }
    $wslPath = ConvertTo-OcWslPath $BridgePath
    $previousEncoding = $OutputEncoding
    try {
        $OutputEncoding = New-Object Text.UTF8Encoding -ArgumentList $false
        $request | & wsl.exe --exec python3 -B $wslPath
        $script:ProductExitCode = $LASTEXITCODE
    } finally {
        $OutputEncoding = $previousEncoding
    }
}

function Get-HostSpec {
    switch ($script:DefaultAgent) {
        "claude" { return [PSCustomObject]@{ Agent = "claude"; Hand = "cc"; Label = "Claude" } }
        "codex" { return [PSCustomObject]@{ Agent = "codex"; Hand = "codex"; Label = "Codex" } }
        "mcp" { return [PSCustomObject]@{ Agent = "mcp"; Hand = "mcp"; Label = "MCP Agent" } }
        "pi" { return [PSCustomObject]@{ Agent = "mcp"; Hand = "pi"; Label = "Pi" } }
        "copilot" { return [PSCustomObject]@{ Agent = "mcp"; Hand = "copilot"; Label = "Copilot" } }
        default { throw "OC Windows launcher contains an unsupported host adapter." }
    }
}

function Get-WslBridgeArgs([string]$Hand) {
    return @("-e", "bash", "-lc", "exec `"`$HOME/.local/bin/oc`" mcp proxy --hand $Hand")
}

function Install-ClaudeBridge {
    $configPath = Join-Path $HOME ".claude.json"
    $config = if (Test-Path $configPath) {
        Get-Content -Raw -Encoding UTF8 $configPath | ConvertFrom-Json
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
        $config = Get-Content -Raw -Encoding UTF8 $configPath | ConvertFrom-Json
        $bridge = $config.mcpServers."oc-app"
        return ([string]$bridge.command -eq "wsl.exe" -and
            ([string[]]$bridge.args -contains 'exec "$HOME/.local/bin/oc" mcp proxy --hand claude-code'))
    } catch { return $false }
}

function Remove-ClaudeBridge {
    $configPath = Join-Path $HOME ".claude.json"
    if (-not (Test-ClaudeBridge)) { return }
    $config = Get-Content -Raw -Encoding UTF8 $configPath | ConvertFrom-Json
    $servers = $config.PSObject.Properties["mcpServers"].Value
    if ($null -eq $servers) { return }
    $prior = $servers.PSObject.Properties["oc-app"]
    if ($null -eq $prior -or [string]$prior.Value.command -ne "wsl.exe") { return }
    $servers.PSObject.Properties.Remove("oc-app")
    $temporary = "$configPath.oc-new"
    Write-Utf8File $temporary (($config | ConvertTo-Json -Depth 50) + "`n")
    Move-Item -Force $temporary $configPath
}

function Get-CodexManagedBlock {
    $arguments = ConvertTo-Json -Compress -InputObject (Get-WslBridgeArgs "codex")
    return "# BEGIN OC managed MCP: oc-app`n[mcp_servers.`"oc-app`"]`ncommand = `"wsl.exe`"`nargs = $arguments`n# END OC managed MCP: oc-app`n"
}

function Install-CodexBridge {
    $configPath = Join-Path $HOME ".codex\config.toml"
    $source = if (Test-Path $configPath) { Get-Content -Raw -Encoding UTF8 $configPath } else { "" }
    $normalized = $source.Replace("`r`n", "`n")
    $block = Get-CodexManagedBlock
    if ($normalized.Contains($block)) { return }
    if ($normalized.Contains("# BEGIN OC managed MCP: oc-app") -or
        $normalized.Contains("# END OC managed MCP: oc-app")) {
        throw "Codex 的 OC 管理块已漂移；已保留原配置。"
    }
    if ($normalized -match '(?m)^\s*\[mcp_servers\.(?:"oc-app"|oc-app)\]\s*$' -or
        $normalized -match '(?m)^\s*mcp_servers\s*=') {
        throw "Codex 已有一个可能冲突的 oc-app MCP 注册；已保留原配置。"
    }
    if ($normalized.Length -gt 0 -and -not $normalized.EndsWith("`n")) { $normalized += "`n" }
    if ($normalized.Length -gt 0) { $normalized += "`n" }
    $temporary = "$configPath.oc-new"
    Write-Utf8File $temporary ($normalized + $block)
    Move-Item -Force $temporary $configPath
}

function Test-CodexBridge {
    $configPath = Join-Path $HOME ".codex\config.toml"
    if (-not (Test-Path $configPath)) { return $false }
    try {
        return (Get-Content -Raw -Encoding UTF8 $configPath).Replace("`r`n", "`n").Contains((Get-CodexManagedBlock))
    } catch { return $false }
}

function Remove-CodexBridge {
    $configPath = Join-Path $HOME ".codex\config.toml"
    if (-not (Test-CodexBridge)) { return }
    $source = (Get-Content -Raw -Encoding UTF8 $configPath).Replace("`r`n", "`n")
    $updated = $source.Replace((Get-CodexManagedBlock), "").TrimEnd() + "`n"
    $temporary = "$configPath.oc-new"
    Write-Utf8File $temporary $updated
    Move-Item -Force $temporary $configPath
}

function Get-GenericRegistrationPath {
    $hand = (Get-HostSpec).Hand
    if ($hand -ne "mcp") { return Join-Path $HOME ".oc\registrations\$hand.json" }
    return Join-Path $HOME ".oc\mcp-registration.json"
}

function Install-GenericBridgeContract {
    $document = [ordered]@{
        schema = "oc.host-mcp-registration/1"
        name = "oc-app"
        transport = [ordered]@{
            type = "stdio"
            command = "wsl.exe"
            args = (Get-WslBridgeArgs (Get-HostSpec).Hand)
        }
    }
    $path = Get-GenericRegistrationPath
    if (Test-Path $path) {
        if (-not (Test-GenericBridgeContract)) {
            throw "Existing generic MCP declaration is not OC-owned; it was preserved."
        }
        return
    }
    Write-Utf8File $path (($document | ConvertTo-Json -Depth 10) + "`n")
}

function Test-GenericBridgeContract {
    $path = Get-GenericRegistrationPath
    if (-not (Test-Path $path)) { return $false }
    try {
        $document = Get-Content -Raw -Encoding UTF8 $path | ConvertFrom-Json
        $transport = $document.transport
        $expected = ConvertTo-Json -Compress -InputObject (Get-WslBridgeArgs (Get-HostSpec).Hand)
        $actual = ConvertTo-Json -Compress -InputObject ([string[]]$transport.args)
        return ($document.schema -eq "oc.host-mcp-registration/1" -and
            $document.name -eq "oc-app" -and [string]$transport.command -eq "wsl.exe" -and
            $transport.type -eq "stdio" -and $actual -eq $expected)
    } catch { return $false }
}

function Remove-GenericBridgeContract {
    if (Test-GenericBridgeContract) { Remove-Item -Force (Get-GenericRegistrationPath) }
}

function Install-HostBridge {
    switch ((Get-HostSpec).Agent) {
        "claude" { Install-ClaudeBridge }
        "codex" { Install-CodexBridge }
        "mcp" { Install-GenericBridgeContract }
    }
}

function Test-HostBridge {
    switch ((Get-HostSpec).Agent) {
        "claude" { return (Test-ClaudeBridge) }
        "codex" { return (Test-CodexBridge) }
        "mcp" { return (Test-GenericBridgeContract) }
    }
}

function Remove-HostBridge {
    switch ((Get-HostSpec).Agent) {
        "claude" { Remove-ClaudeBridge }
        "codex" { Remove-CodexBridge }
        "mcp" { Remove-GenericBridgeContract }
    }
}

function Start-OcBootstrap {
    Assert-WslReady
    Install-OcWindowsFacade
    $spec = Get-HostSpec
    if ($script:OcBaseUrl.Contains("'")) { throw "OC public URL contains an unsupported character" }
    $install = "curl -fsSL '$($script:OcBaseUrl)/oc' | bash -s -- " + '"$@"'
    Invoke-WslBash $install @("--agent", $spec.Agent, "--defer-hand-adapter")
}

function Complete-OcBootstrap([string]$AuthorizationCode) {
    if ($AuthorizationCode -notmatch '^[A-Za-z0-9-]{4,64}$') {
        throw "用法：oc join <浏览器显示的一次性验证码>"
    }
    Assert-WslReady
    $code = $AuthorizationCode.ToUpperInvariant()
    $spec = Get-HostSpec
    Invoke-WslOc @("bootstrap", "--agent", $spec.Agent, "--defer-hand-adapter", "--code", $code)
    Install-HostBridge
    Write-Host "✅ 当前 Windows 电脑上的 $($spec.Label) 已接入 OC。"
    if ($spec.Agent -eq "mcp") {
        Write-Host "请让当前 Agent 按 $((Get-GenericRegistrationPath)) 注册这个标准 stdio MCP server。"
    } else {
        Write-Host "请新建一个 $($spec.Label) 对话；OC 能力会通过 MCP 自动出现。"
    }
}

function Start-OcEnrollment([string[]]$Arguments) {
    $agent = ""
    for ($i = 0; $i -lt $Arguments.Count; $i++) {
        if ($Arguments[$i] -eq "--agent" -and ($i + 1) -lt $Arguments.Count) {
            $agent = $Arguments[$i + 1]
        }
    }
    switch ($agent) {
        { $_ -in @("cc", "claude-code") } { $agent = "claude" }
        "github-copilot" { $agent = "copilot" }
    }
    if ($agent -notin @("claude", "codex", "pi", "copilot", "mcp")) {
        throw "oc enroll --agent claude|codex|pi|copilot|mcp --managed --confirmed (or --mcp-only)"
    }
    $managed = $Arguments -contains "--managed"
    $mcpOnly = $Arguments -contains "--mcp-only"
    if ($managed -eq $mcpOnly -or ($managed -and $Arguments -notcontains "--confirmed")) {
        throw "Enrollment requires an explicit scope; managed Host installation/activation requires --confirmed."
    }
    # Validate before touching Windows configuration or installing the Client.
    foreach ($argument in $Arguments) {
        if ($argument -in @("--defer-hand-adapter", "--external-adapter-verified")) {
            throw "These flags belong to the owned Windows facade, not public enrollment."
        }
    }
    Assert-WslReady
    Install-OcWindowsFacade
    $script:DefaultAgent = $agent
    Install-HostBridge
    $forwarded = @("enroll") + $Arguments + @("--defer-hand-adapter")
    if ($agent -in @("claude", "codex") -and (Test-HostBridge)) {
        $forwarded += "--external-adapter-verified"
    }
    if ($script:OcBaseUrl.Contains("'")) { throw "OC public URL contains an unsupported character" }
    $script = 'if [ ! -x "$HOME/.local/bin/oc" ]; then mkdir -p "$HOME/.local/bin"; curl -fsSL ' +
        "'$($script:OcBaseUrl)/oc'" +
        ' -o "$HOME/.local/bin/oc" && chmod +x "$HOME/.local/bin/oc" || exit; fi; exec "$HOME/.local/bin/oc" "$@"'
    # stdout is the same stage/result DTO as POSIX. A partial/waiting result is
    # not replaced with a Windows "ready" banner.
    Invoke-WslBash $script $forwarded
}

# `irm <url> | iex` has no script path. Persist this small Windows facade so
# the Agent can finish the same flow after the browser returns a short code.
if (-not $PSCommandPath) {
    Install-OcWindowsFacade
    & $script:InstalledScript "bootstrap"
    return
}

switch ($Command.ToLowerInvariant()) {
    "product-rpc" {
        Invoke-ProductRpc ([string]($CommandArgs | Select-Object -First 1))
        exit $script:ProductExitCode
    }
    "bootstrap" { Start-OcBootstrap }
    "enroll" { Start-OcEnrollment $CommandArgs }
    "join" { Complete-OcBootstrap ([string]($CommandArgs | Select-Object -First 1)) }
    "sync" {
        Assert-WslReady
        $spec = Get-HostSpec
        Invoke-WslOc @("sync")
        Install-OcWindowsFacade
        Install-HostBridge
        Write-Host "✅ WSL Client 与 Windows $($spec.Label) adapter 已同步。"
    }
    "doctor" {
        Assert-WslReady
        $spec = Get-HostSpec
        Invoke-WslOc @("doctor")
        if (Test-HostBridge) { Write-Host "  Windows $($spec.Label) MCP 注册:✓" }
        else { throw "Windows MCP 注册缺失或漂移；请运行 oc.cmd sync。" }
    }
    "leave" {
        Assert-WslReady
        $leaveArgs = @($CommandArgs)
        if (($leaveArgs -notcontains "--all") -and ($leaveArgs -notcontains "--hand")) {
            $leaveArgs += @("--hand", (Get-HostSpec).Hand)
        }
        Invoke-WslOc (@("leave") + $leaveArgs)
        if ($CommandArgs -contains "--yes") { Remove-HostBridge }
    }
    default {
        Assert-WslReady
        Invoke-WslOc (@($Command) + $CommandArgs)
    }
}
