[CmdletBinding()]
param(
  [Parameter(Mandatory = $true)][string] $InstallRoot,
  [Parameter(Mandatory = $true)][string] $StateDirectory,
  [Parameter(Mandatory = $true)][string] $Output,
  [string] $LocalOrigin = 'http://127.0.0.1:8787',
  [string] $MachineId = '',
  [string] $UpgradeReceipt = '',
  [ValidateSet('daily', 'regression', 'onboarding', 'upgrade', 'chaos')][string] $Source = 'daily',
  [ValidateSet('pass', 'friction', 'error', 'unexercised')][string] $FounderVerdict = 'unexercised'
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$verdictValues = @{
  pass = -join @([char]0x7B26, [char]0x5408)
  friction = -join @([char]0x6709, [char]0x6469, [char]0x64E6)
  error = -join @([char]0x9519, [char]0x8BEF)
  unexercised = -join @([char]0x672A, [char]0x6F14, [char]0x7EC3)
}
$founderValue = $verdictValues[$FounderVerdict]

function Full-Path([string] $Value) {
  # Keep Windows PowerShell 5.1 compatibility: accept only an explicit local
  # drive and reject drive-relative or UNC paths.
  if ($Value -notmatch '^[A-Za-z]:[\\/]') { throw 'Paths must be absolute local-drive paths.' }
  return [IO.Path]::GetFullPath($Value)
}

function File-Digest([string] $Path) {
  $stream = [IO.File]::OpenRead($Path)
  try {
    $sha = [Security.Cryptography.SHA256]::Create()
    try { return ([BitConverter]::ToString($sha.ComputeHash($stream))).Replace('-', '').ToLowerInvariant() }
    finally { $sha.Dispose() }
  } finally { $stream.Dispose() }
}

function Require-AbsoluteDirectory([string] $Path, [string] $Label) {
  $resolved = Full-Path $Path
  if (-not (Test-Path -LiteralPath $resolved -PathType Container)) {
    throw "$Label must be an existing absolute directory."
  }
  return (Get-Item -LiteralPath $resolved).FullName
}

function Require-AbsoluteFile([string] $Path, [string] $Label) {
  $resolved = Full-Path $Path
  if (-not (Test-Path -LiteralPath $resolved -PathType Leaf)) {
    throw "$Label must be an existing absolute file."
  }
  $item = Get-Item -LiteralPath $resolved -Force
  if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) {
    throw "$Label must not be a link."
  }
  return $item.FullName
}

function Require-Properties($Value, [string[]] $Names, [string] $Label) {
  if ($null -eq $Value) { throw "$Label must be an object." }
  $actual = @($Value.PSObject.Properties.Name)
  if ($actual.Count -ne $Names.Count) { throw "$Label fields are invalid." }
  foreach ($name in $Names) {
    if ($actual -notcontains $name) { throw "$Label fields are invalid." }
  }
}

function Read-UpgradeReceipt([string] $Path) {
  $receiptPath = Require-AbsoluteFile $Path 'UpgradeReceipt'
  $receipt = Get-Content -LiteralPath $receiptPath -Raw | ConvertFrom-Json
  Require-Properties $receipt @('schema', 'observed_at', 'status', 'candidate', 'rollback',
    'install_directory', 'preserved', 'health', 'failure') 'UpgradeReceipt'
  if ($receipt.schema -ne 'oc.windows-field-upgrade/1' -or
      @('accepted', 'rolled-back', 'rollback-failed') -notcontains $receipt.status) {
    throw 'UpgradeReceipt schema or status is invalid.'
  }
  foreach ($entry in @(@('candidate', $receipt.candidate), @('rollback', $receipt.rollback))) {
    Require-Properties $entry[1] @('filename', 'sha256', 'app_version', 'runtime_release', 'authenticode') $entry[0]
    if ([string]$entry[1].sha256 -notmatch '^[a-fA-F0-9]{64}$' -or
        [string]$entry[1].app_version -notmatch '^\d+\.\d+\.\d+$' -or
        [string]$entry[1].runtime_release -notmatch '[0-9a-f]{7,40}$') {
      throw "UpgradeReceipt $($entry[0]) identity is invalid."
    }
  }
  if (@('accepted', 'rolled-back') -contains $receipt.status) {
    if ($null -eq $receipt.preserved -or $receipt.preserved.ok -ne $true -or $null -eq $receipt.health) {
      throw 'A completed UpgradeReceipt must prove health and preservation.'
    }
  }
  $name = [IO.Path]::GetFileName($receiptPath)
  if ($name -notmatch '^[A-Za-z0-9][A-Za-z0-9._-]{0,159}$') {
    throw 'UpgradeReceipt filename is not safe for a field observation.'
  }
  return [ordered]@{ document = $receipt; path = $receiptPath; name = $name; sha256 = File-Digest $receiptPath }
}

function Safe-MachineId([string] $Value) {
  $slug = ($Value.Trim().ToLowerInvariant() -replace '[^a-z0-9._-]+', '-').Trim('-._')
  if (-not $slug) { $slug = 'windows-machine' }
  if ($slug.Length -lt 3) { $slug += '-oc' }
  if ($slug.Length -gt 100) { $slug = $slug.Substring(0, 100) }
  return $slug
}

function Database-Observation([string] $Runtime, [string] $Database) {
  $python = Join-Path $Runtime 'python\python.exe'
  if (-not (Test-Path -LiteralPath $python -PathType Leaf) -or
      -not (Test-Path -LiteralPath $Database -PathType Leaf)) {
    return [ordered]@{ quick_check = 'missing'; tasks = -1; comments = -1 }
  }
  $program = @'
import json
import sqlite3
import sys
from pathlib import Path

uri = Path(sys.argv[1]).resolve().as_uri() + "?mode=ro"
connection = sqlite3.connect(uri, uri=True)
try:
    print(json.dumps({
        "quick_check": connection.execute("PRAGMA quick_check").fetchone()[0],
        "tasks": connection.execute("SELECT COUNT(*) FROM work_task").fetchone()[0],
        "comments": connection.execute("SELECT COUNT(*) FROM work_task_comment").fetchone()[0],
    }, sort_keys=True))
finally:
    connection.close()
'@
  $probe = Join-Path ([IO.Path]::GetTempPath()) ("oc-field-observe-{0}.py" -f [Guid]::NewGuid().ToString('N'))
  try {
    [IO.File]::WriteAllText($probe, $program, [Text.UTF8Encoding]::new($false))
    $value = & $python -I $probe $Database
    if ($LASTEXITCODE -ne 0) { throw 'The bundled database observation failed.' }
    return ($value | ConvertFrom-Json)
  } finally {
    Remove-Item -LiteralPath $probe -Force -ErrorAction SilentlyContinue
  }
}

$InstallRoot = Require-AbsoluteDirectory $InstallRoot 'InstallRoot'
$StateDirectory = Require-AbsoluteDirectory $StateDirectory 'StateDirectory'
$outputPath = Full-Path $Output
$outputParent = Split-Path -Parent $outputPath
if (-not (Test-Path -LiteralPath $outputParent -PathType Container)) {
  throw 'Output parent directory does not exist.'
}
if (Test-Path -LiteralPath $outputPath) {
  $existing = Get-Item -LiteralPath $outputPath -Force
  if ($existing.Attributes -band [IO.FileAttributes]::ReparsePoint) {
    throw 'Output must not be a link.'
  }
}

$runtimeRoot = Join-Path $InstallRoot 'resources\runtime'
$manifestPath = Join-Path $runtimeRoot 'runtime.json'
$statePath = Join-Path $StateDirectory 'state.json'
$nativePath = Join-Path $StateDirectory 'instance\config\native.json'
$databasePath = Join-Path $StateDirectory 'instance\data\oc\state\oc.db'
$executable = Join-Path $InstallRoot 'OC.exe'
foreach ($required in @($manifestPath, $statePath, $executable)) {
  if (-not (Test-Path -LiteralPath $required -PathType Leaf)) {
    throw "Required installed OC file is missing: $required"
  }
}
$manifest = Get-Content -LiteralPath $manifestPath -Raw | ConvertFrom-Json
$desktopState = Get-Content -LiteralPath $statePath -Raw | ConvertFrom-Json
$clientMode = [string]$desktopState.mode
$phase = [string]$desktopState.phase
if ([string]::IsNullOrWhiteSpace($clientMode) -and $phase -eq 'unconfigured') {
  $clientMode = 'unconfigured'
}
if (@('create', 'join', 'unconfigured') -notcontains $clientMode) {
  throw 'Desktop state does not declare a supported client mode.'
}
$native = $null
$instanceId = $null
$database = [ordered]@{ quick_check = 'not-applicable'; tasks = -1; comments = -1 }
if ($clientMode -eq 'create') {
  if (-not (Test-Path -LiteralPath $nativePath -PathType Leaf)) {
    throw "Required local OC identity is missing: $nativePath"
  }
  $native = Get-Content -LiteralPath $nativePath -Raw | ConvertFrom-Json
  $instanceId = [string]$native.instance_id
  if ($instanceId -notmatch '^[a-f0-9]{32}$') { throw 'Local OC Instance ID is invalid.' }
  $database = Database-Observation $runtimeRoot $databasePath
}
$upgrade = if ($UpgradeReceipt) { Read-UpgradeReceipt $UpgradeReceipt } else { $null }
if ($Source -eq 'upgrade' -and $null -eq $upgrade) {
  throw 'Source upgrade requires an UpgradeReceipt.'
}

$origin = if ($clientMode -eq 'join') { [string]$desktopState.endpoint } elseif ($clientMode -eq 'create') {
  $LocalOrigin.TrimEnd('/')
} else { '' }
if ($clientMode -eq 'join') {
  $remoteUri = $null
  if (-not [Uri]::TryCreate($origin, [UriKind]::Absolute, [ref]$remoteUri) -or
      $remoteUri.Scheme -ne 'https' -or $remoteUri.Query -or $remoteUri.Fragment -or
      $remoteUri.AbsolutePath -ne '/') {
    throw 'Joined OC endpoint must be one HTTPS origin.'
  }
  $origin = $origin.TrimEnd('/')
}
$healthOk = $false
$setup = $null
if ($origin) {
  try {
    $null = Invoke-RestMethod -Uri "$origin/healthz" -Method Get -TimeoutSec 10
    $healthOk = $true
  } catch { $healthOk = $false }
  try { $setup = Invoke-RestMethod -Uri "$origin/api/setup" -Method Get -TimeoutSec 10 } catch { $setup = $null }
}
$direct = if ($null -ne $setup -and $setup.PSObject.Properties.Name -contains 'direct_mcp') {
  $setup.direct_mcp
} else { $null }
$directOk = ($null -ne $direct -and
  $setup.schema_version -eq 'oc.agent-setup/2' -and
  $direct.endpoint -eq "$origin/mcp" -and
  $direct.transport -eq 'streamable-http' -and
  $direct.authorization -eq 'oauth-authorization-code-pkce')
$process = Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq $executable } | Select-Object -First 1
$running = $null -ne $process
$databaseOk = $database.quick_check -eq 'ok' -and $database.tasks -ge 0 -and $database.comments -ge 0
$healthy = switch ($clientMode) {
  'create' { $phase -eq 'ready' -and $healthOk -and $directOk -and $running -and $databaseOk }
  'join' { $phase -eq 'ready' -and $healthOk -and $directOk -and $running }
  default { $phase -eq 'unconfigured' -and $running }
}

$os = Get-CimInstance Win32_OperatingSystem
$disk = Get-CimInstance Win32_LogicalDisk -Filter "DeviceID='$([IO.Path]::GetPathRoot($StateDirectory).TrimEnd('\'))'"
$proxyEnabled = $false
try {
  $internet = Get-ItemProperty -LiteralPath 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings'
  $proxyEnabled = [int]$internet.ProxyEnable -eq 1
} catch { $proxyEnabled = $false }
$defender = 'unknown'
try {
  $mp = Get-MpComputerStatus
  $defender = if ($mp.AntivirusEnabled) { 'enabled' } else { 'disabled' }
} catch { $defender = 'unknown' }
$agentVersion = 'unknown'
try {
  $line = (& codex --version 2>$null | Select-Object -First 1)
  if ($line) { $agentVersion = [string]$line }
} catch { $agentVersion = 'unknown' }

$release = [string]$manifest.release_id
$sourceRevision = $null
if ($release -match '([0-9a-f]{7,40})$') { $sourceRevision = $Matches[1] }
$fileVersion = [string](Get-Item -LiteralPath $executable).VersionInfo.FileVersion
$reportSource = $Source
$title = switch ($clientMode) {
  'create' { if ($healthy) { 'Windows local OC deterministic health passed' } else { 'Windows local OC deterministic health failed' } }
  'join' { if ($healthy) { 'Windows Client central-OC connection passed' } else { 'Windows Client central-OC connection failed' } }
  default { if ($healthy) { 'Windows Client first-launch shell passed' } else { 'Windows Client first-launch shell failed' } }
}
$severity = if ($healthy) { 'none' } else { 'high' }
$rollbackImpact = if ($healthy) { 'none' } else { 'unknown' }
$expected = switch ($clientMode) {
  'create' { 'The installed Windows OC is running, its local API and direct OAuth MCP setup contract are healthy, and its retained database passes a read-only integrity check.' }
  'join' { 'The installed Windows Client is running in join mode, its central OC is reachable over HTTPS, and the central direct OAuth MCP setup contract is healthy.' }
  default { 'The newly installed Windows Client opens its unconfigured onboarding shell without starting a local OC or inventing a local Instance.' }
}
$candidate = if ($sourceRevision) { [ordered]@{
  source_revision = $sourceRevision
  app_version = $fileVersion
  runtime_release = $release
  result = if ($healthy) { 'accepted' } else { 'rejected' }
  fixing_commit = $null
}} else { $null }
$evidence = @()
if ($null -ne $upgrade) {
  $reportSource = 'upgrade'
  $receipt = $upgrade.document
  $attempted = $receipt.candidate
  $attemptedRevision = $null
  if ([string]$attempted.runtime_release -match '([0-9a-f]{7,40})$') { $attemptedRevision = $Matches[1] }
  if (-not $attemptedRevision) { throw 'UpgradeReceipt candidate has no source revision.' }
  $result = switch ($receipt.status) {
    'accepted' { 'accepted' }
    'rolled-back' { 'rolled-back' }
    default { 'rejected' }
  }
  $candidate = [ordered]@{
    source_revision = $attemptedRevision
    app_version = [string]$attempted.app_version
    runtime_release = [string]$attempted.runtime_release
    result = $result
    fixing_commit = $null
  }
  $evidence = @([ordered]@{ kind = 'upgrade-receipt'; name = $upgrade.name;
    sha256 = $upgrade.sha256; redacted = $true })
  $expected = 'The approved Windows candidate preserves its client or local Instance state and reaches mode-appropriate health, or the steward restores the separately verified rollback version.'
  switch ($receipt.status) {
    'accepted' {
      $title = if ($healthy) { 'Windows OC upgrade accepted and post-upgrade health passed' } else { 'Windows OC accepted upgrade is no longer healthy' }
      $severity = if ($healthy) { 'none' } else { 'high' }
      $rollbackImpact = if ($healthy) { 'none' } else { 'unknown' }
      $final = $receipt.candidate
    }
    'rolled-back' {
      $title = 'Windows OC candidate failed and automatic rollback recovered the Instance'
      $severity = 'high'
      $rollbackImpact = 'rolled-back'
      $final = $receipt.rollback
    }
    default {
      $title = 'Windows OC candidate and automatic rollback failed'
      $severity = 'critical'
      $rollbackImpact = 'data-risk'
      $final = $null
    }
  }
  if ($null -ne $final -and
      ($release -ne [string]$final.runtime_release -or
       -not $fileVersion.StartsWith([string]$final.app_version, [StringComparison]::Ordinal))) {
    throw 'Installed OC does not match the final version recorded by UpgradeReceipt.'
  }
}
$observationOk = $healthy -and ($null -eq $upgrade -or $upgrade.document.status -eq 'accepted')
$observed = (Get-Date).ToUniversalTime()
$idMachine = Safe-MachineId $(if ($MachineId) { $MachineId } else { $env:COMPUTERNAME })
$observationId = "{0}-{1}-{2}" -f $idMachine, $observed.ToString('yyyyMMddTHHmmssZ').ToLowerInvariant(), $clientMode
$actual = ("client_mode={0}; phase={1}; app_running={2}; health={3}; direct_mcp={4}; " +
  "database={5}; tasks={6}; comments={7}; app={8}; runtime={9}") -f $clientMode, $phase,
  $running, $healthOk, $directOk, $database.quick_check, $database.tasks, $database.comments,
  $fileVersion, $release
if ($null -ne $upgrade) { $actual += "; upgrade_status=$($upgrade.document.status); receipt_sha256=$($upgrade.sha256)" }
$steps = switch ($clientMode) {
  'create' { @(
    'Read the installed protected runtime, desktop state and native Instance identity.',
    'Probe loopback health and the exact direct OAuth MCP setup contract.',
    'Open the retained SQLite database read-only and run PRAGMA quick_check.',
    'Record only bounded environment and count observations; do not read conversations or credentials.'
  ) }
  'join' { @(
    'Read the installed protected runtime and the bounded desktop connection state.',
    'Require one HTTPS central OC origin and probe its health and direct OAuth MCP setup contract.',
    'Confirm the installed Client process remains running in ready join mode.',
    'Record no browser session, conversation, credential or remote business data.'
  ) }
  default { @(
    'Read the installed protected runtime and bounded desktop state.',
    'Confirm no local Instance identity or database is invented before onboarding.',
    'Confirm the installed Client process remains running at the unconfigured first-launch phase.',
    'Record no browser session, conversation or credential.'
  ) }
}

$report = [ordered]@{
  schema = 'oc.windows-field-observation/2'
  observation_id = $observationId
  observed_at = $observed.ToString('o')
  source = $reportSource
  project = 'windows-field-lab'
  environment = [ordered]@{
    machine_id = $idMachine
    client_mode = $clientMode
    instance_id = $instanceId
    oc_app_version = $fileVersion
    runtime_release = $release
    windows_build = "$($os.Caption) $($os.Version) build $($os.BuildNumber)"
    locale = [Globalization.CultureInfo]::CurrentCulture.Name
    architecture = $env:PROCESSOR_ARCHITECTURE
    memory_bytes = [int64]$os.TotalVisibleMemorySize * 1024
    free_disk_bytes = if ($null -ne $disk) { [int64]$disk.FreeSpace } else { 0 }
    defender = $defender
    proxy = if ($proxyEnabled) { 'configured' } else { 'none' }
    agents = @([ordered]@{ product = 'Codex'; version = $agentVersion })
  }
  observation = [ordered]@{
    title = $title
    severity = $severity
    reproducibility = 'always'
    expected = $expected
    actual = $actual
    steps = $steps
    founder_verdict = $founderValue
    rollback_impact = $rollbackImpact
  }
  evidence = $evidence
  candidate = $candidate
}

$temporary = "$outputPath.partial-$([Guid]::NewGuid().ToString('N'))"
try {
  $json = $report | ConvertTo-Json -Depth 8
  [IO.File]::WriteAllText($temporary, $json + "`n", [Text.UTF8Encoding]::new($false))
  Move-Item -LiteralPath $temporary -Destination $outputPath -Force
} finally {
  Remove-Item -LiteralPath $temporary -Force -ErrorAction SilentlyContinue
}
$summary = [ordered]@{
  ok = $observationOk
  report = $outputPath
  observation_id = $observationId
  client_mode = $clientMode
  instance_id = $instanceId
  app_version = $fileVersion
  runtime_release = $release
  direct_mcp = $directOk
  database_integrity = $database.quick_check
  tasks = $database.tasks
  comments = $database.comments
}
$summary | ConvertTo-Json -Depth 4
if (-not $observationOk) { exit 2 }
