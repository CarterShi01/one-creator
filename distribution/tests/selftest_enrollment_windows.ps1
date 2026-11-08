$ErrorActionPreference = "Stop"
$root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$sourcePath = Join-Path $root "distribution\cli\oc.ps1"
$scratch = Join-Path $root ("distribution\.gen\enrollment-windows-" + [Guid]::NewGuid().ToString("N"))
$script:EnrollmentTestHome = Join-Path $scratch "home"
[IO.Directory]::CreateDirectory($script:EnrollmentTestHome) | Out-Null
$source = [IO.File]::ReadAllText($sourcePath)
$source = $source.Substring(0, $source.IndexOf('# `irm <url> | iex`'))
$source = $source.Replace('$HOME', '$script:EnrollmentTestHome')

function Assert-Test([bool]$Value, [string]$Message) {
    if (-not $Value) { throw $Message }
}

try {
    . ([ScriptBlock]::Create($source))
    $script:OcBaseUrl = "https://oc.example.test"
    $script:FacadeInstalls = 0
    $script:Forwarded = @()
    function Assert-WslReady { }
    function Install-OcWindowsFacade { $script:FacadeInstalls++ }
    function Invoke-WslBash([string]$Script, [string[]]$Arguments = @()) {
        $script:Forwarded = $Arguments
    }
    $consentDenied = $false
    try { Start-OcEnrollment @("--agent", "codex", "--managed") }
    catch { $consentDenied = $true }
    Assert-Test $consentDenied "Managed enrollment silently accepted missing confirmation."
    Assert-Test ($script:FacadeInstalls -eq 0) "Consent failure installed Windows facade."
    Assert-Test ($script:Forwarded.Count -eq 0) "Consent failure invoked WSL."

    $config = Join-Path $script:EnrollmentTestHome ".codex\config.toml"
    $original = "# original user comments`nmodel = `"original`"`n[mcp_servers.foreign]`ncommand = `"foreign`"`n"
    Write-Utf8File $config $original
    Start-OcEnrollment @("--agent", "codex", "--managed", "--confirmed", "--code", "BROWSER-CODE")
    Assert-Test ([IO.File]::ReadAllText($config).StartsWith($original)) "Codex original configuration changed."
    Assert-Test ($script:Forwarded[0] -eq "enroll") "Windows facade forwarded another flow."
    foreach ($argument in @("--managed", "--confirmed", "--code", "BROWSER-CODE",
                            "--defer-hand-adapter", "--external-adapter-verified")) {
        Assert-Test ($script:Forwarded -contains $argument) ("Missing forwarded argument: " + $argument)
    }
    Start-OcEnrollment @("--agent", "codex", "--managed", "--confirmed")
    Assert-Test (([regex]::Matches([IO.File]::ReadAllText($config), "# BEGIN OC managed MCP")).Count -eq 1) "Retry duplicated MCP registration."
    $foreign = "[mcp_servers.`"oc-app`"]`ncommand = `"foreign-owner`"`n"
    Write-Utf8File $config $foreign
    $collisionDenied = $false
    try { Start-OcEnrollment @("--agent", "codex", "--mcp-only") }
    catch { $collisionDenied = $true }
    Assert-Test $collisionDenied "Foreign registration was silently adopted."
    Assert-Test ([IO.File]::ReadAllText($config) -eq $foreign) "Foreign configuration was overwritten."
    Start-OcEnrollment @("--agent", "mcp", "--mcp-only")
    Assert-Test ($script:Forwarded -contains "--mcp-only") "MCP-only scope was lost."
    Assert-Test ($script:Forwarded -notcontains "--managed") "MCP-only silently enabled Host."
    Assert-Test ($script:Forwarded -notcontains "--external-adapter-verified") "Generic native registration was falsely verified."
    foreach ($agent in @("pi", "copilot")) {
        Start-OcEnrollment @("--agent", $agent, "--mcp-only")
        $document = Get-Content -Raw -Encoding UTF8 (Get-GenericRegistrationPath) | ConvertFrom-Json
        Assert-Test ($document.transport.args[-1].EndsWith("--hand $agent")) "Generic Agent did not retain its separate workload subject."
        Assert-Test ($script:Forwarded -notcontains "--external-adapter-verified") "Generic Agent native capture was falsely verified."
    }
    Write-Output "Windows enrollment facade: 7 effect-double cases passed."
} finally {
    Remove-Item -LiteralPath $scratch -Recurse -Force
}
