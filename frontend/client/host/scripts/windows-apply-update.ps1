[CmdletBinding()]
param(
  [Parameter(Mandatory = $true)] [string] $PlanPath
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

function Full-LocalPath([string] $Value, [string] $Label) {
  if ($Value -notmatch '^[A-Za-z]:[\\/]') { throw "$Label must be an absolute local-drive path." }
  $resolved = [IO.Path]::GetFullPath($Value)
  if ($resolved -eq [IO.Path]::GetPathRoot($resolved)) { throw "$Label cannot be a filesystem root." }
  return $resolved
}

function Owned-File([string] $Value, [string] $Label) {
  $resolved = Full-LocalPath $Value $Label
  $item = Get-Item -LiteralPath $resolved -Force
  if ($item.PSIsContainer -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
    throw "$Label must be one regular, unlinked file."
  }
  return $item.FullName
}

function File-Digest([string] $Path) {
  if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { return $null }
  $stream = [IO.File]::OpenRead($Path)
  try {
    $sha = [Security.Cryptography.SHA256]::Create()
    try { return ([BitConverter]::ToString($sha.ComputeHash($stream))).Replace('-', '').ToLowerInvariant() }
    finally { $sha.Dispose() }
  } finally { $stream.Dispose() }
}

function Failure-Text([string] $Value) {
  if ($Value.Length -le 2000) { return $Value }
  return $Value.Substring(0, 2000)
}

function Write-Receipt($Receipt) {
  $parent = Split-Path -Parent $script:ReceiptFile
  if (-not (Test-Path -LiteralPath $parent)) { New-Item -ItemType Directory -Path $parent | Out-Null }
  $temporary = "$($script:ReceiptFile).partial-$([Guid]::NewGuid().ToString('N'))"
  try {
    [IO.File]::WriteAllText($temporary, (($Receipt | ConvertTo-Json -Depth 8) + [Environment]::NewLine))
    Move-Item -LiteralPath $temporary -Destination $script:ReceiptFile -Force
  } finally { Remove-Item -LiteralPath $temporary -Force -ErrorAction SilentlyContinue }
}

function Assert-ExactProperties($Value, [string[]] $Expected, [string] $Label) {
  if ($null -eq $Value) { throw "$Label is missing." }
  $actualNames = @($Value.PSObject.Properties.Name | Sort-Object)
  $expectedNames = @($Expected | Sort-Object)
  if (($actualNames -join "`n") -ne ($expectedNames -join "`n")) {
    throw "$Label has unexpected fields."
  }
}

function Read-LaunchEvidence {
  $deadline = (Get-Date).AddSeconds(10)
  do {
    if (Test-Path -LiteralPath $script:LaunchFile -PathType Leaf) {
      $launch = Get-Content -LiteralPath $script:LaunchFile -Raw | ConvertFrom-Json
      Assert-ExactProperties $launch @(
        'schema', 'nonce', 'pid', 'observed_at', 'executable', 'argument_count'
      ) 'Update launch evidence'
      if ($launch.schema -ne 'oc.windows-update-launch/1' -or $launch.nonce -ne $HandoffNonce -or
          [int64]$launch.pid -lt 1 -or [int64]$launch.pid -gt 2147483647 -or
          [string]::IsNullOrWhiteSpace([string]$launch.observed_at)) {
        throw 'Update launch evidence is invalid.'
      }
      return $launch
    }
    Start-Sleep -Milliseconds 50
  } while ((Get-Date) -lt $deadline)
  throw 'Update launch evidence was not written.'
}

function Write-Handoff {
  $launch = Read-LaunchEvidence
  $parent = Split-Path -Parent $script:HandoffFile
  if (-not (Test-Path -LiteralPath $parent)) { New-Item -ItemType Directory -Path $parent | Out-Null }
  $temporary = "$($script:HandoffFile).partial-$([Guid]::NewGuid().ToString('N'))"
  $value = [ordered]@{
    schema = 'oc.windows-update-handoff/2'
    nonce = $HandoffNonce
    launcher_pid = [int]$launch.pid
    pid = $PID
    observed_at = (Get-Date).ToUniversalTime().ToString('o')
  }
  try {
    [IO.File]::WriteAllText($temporary, (($value | ConvertTo-Json -Compress) + [Environment]::NewLine))
    Move-Item -LiteralPath $temporary -Destination $script:HandoffFile -Force
  } finally { Remove-Item -LiteralPath $temporary -Force -ErrorAction SilentlyContinue }
}

$script:DurableTables = @(
  'area', 'focus', 'goal', 'message', 'notification_subscription',
  'oc_account_identity', 'oc_account_user', 'oc_scope_membership', 'oc_team_authority',
  'oc_team_record', 'oc_tenant', 'project', 'project_member', 'record',
  'work_board', 'work_task', 'work_task_comment', 'work_task_dependency'
)

function Database-Fingerprint {
  $database = Join-Path $script:StateDirectory 'instance\data\oc\state\oc.db'
  $runtime = Join-Path $script:InstallRoot 'resources\runtime'
  $python = Join-Path $runtime 'python\python.exe'
  if (-not (Test-Path -LiteralPath $database -PathType Leaf) -or
      -not (Test-Path -LiteralPath $python -PathType Leaf)) {
    return [ordered]@{ bytes = 0; quick_check = 'missing'; durable_counts = [ordered]@{} }
  }
  $program = @'
import json
import sqlite3
import sys
from pathlib import Path

uri = Path(sys.argv[1]).resolve().as_uri() + "?mode=ro"
connection = sqlite3.connect(uri, uri=True)
try:
    known = {row[0] for row in connection.execute(
        "SELECT name FROM sqlite_master WHERE type='table'"
    )}
    counts = {}
    for name in sys.argv[2:]:
        if name in known:
            quoted = '"' + name.replace('"', '""') + '"'
            counts[name] = connection.execute(f"SELECT COUNT(*) FROM {quoted}").fetchone()[0]
    print(json.dumps({
        "quick_check": connection.execute("PRAGMA quick_check").fetchone()[0],
        "durable_counts": counts,
    }, sort_keys=True))
finally:
    connection.close()
'@
  $probe = Join-Path ([IO.Path]::GetTempPath()) ("oc-client-update-db-{0}.py" -f [Guid]::NewGuid().ToString('N'))
  try {
    [IO.File]::WriteAllText($probe, $program, [Text.UTF8Encoding]::new($false))
    $output = & $python -I $probe $database $script:DurableTables
    if ($LASTEXITCODE -ne 0) { throw 'OC database preservation probe failed.' }
  } finally { Remove-Item -LiteralPath $probe -Force -ErrorAction SilentlyContinue }
  $result = $output | ConvertFrom-Json
  return [ordered]@{
    bytes = (Get-Item -LiteralPath $database).Length
    quick_check = $result.quick_check
    durable_counts = $result.durable_counts
  }
}

function Assert-Artifact([string] $Path, [string] $Digest, [string] $Label, [bool] $AllowUnsigned) {
  if ((File-Digest $Path) -ne $Digest.ToLowerInvariant()) {
    throw "$Label SHA-256 differs from its approved value."
  }
  $signature = Get-AuthenticodeSignature -LiteralPath $Path
  if ($signature.Status -ne [System.Management.Automation.SignatureStatus]::Valid -and
      (-not $AllowUnsigned -or $signature.Status -ne [System.Management.Automation.SignatureStatus]::NotSigned)) {
    throw "$Label Authenticode status is $($signature.Status)."
  }
  return $signature.Status.ToString()
}

function Stop-Installed([bool] $RequireSafePreparation) {
  # An upgrade is not an uninstall. In particular, prepare-uninstall revokes a
  # joined Agent and clears a browser-only placement. Ask only a local center
  # to stop; a remote Client has no product runtime to mutate here.
  try {
    $runtime = Join-Path $script:InstallRoot 'resources\runtime'
    $status = Invoke-Runtime $runtime 'status'
    if ($status.mode -eq 'create' -and $status.local.live) {
      $stopped = Invoke-Runtime $runtime 'stop'
      if ($stopped.local.live) { throw 'local OC remained live after its stop request.' }
    }
  } catch { if ($RequireSafePreparation) { throw } }
  $prefix = $script:InstallRoot.TrimEnd('\') + '\'
  Get-CimInstance Win32_Process | Where-Object {
    $_.ExecutablePath -and $_.ExecutablePath.StartsWith($prefix, [StringComparison]::OrdinalIgnoreCase)
  } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
  $deadline = (Get-Date).AddSeconds(30)
  do {
    $remaining = @(Get-CimInstance Win32_Process | Where-Object {
      $_.ExecutablePath -and $_.ExecutablePath.StartsWith($prefix, [StringComparison]::OrdinalIgnoreCase)
    })
    if (-not $remaining) { return }
    Start-Sleep -Milliseconds 500
  } while ((Get-Date) -lt $deadline)
  throw 'OC process tree did not stop within 30 seconds.'
}

function State-Fingerprint {
  $instance = Join-Path $script:StateDirectory 'instance'
  $native = Join-Path $instance 'config\native.json'
  $placement = Get-Content -LiteralPath $native -Raw | ConvertFrom-Json
  $profile = Join-Path $env:APPDATA 'OC'
  return [ordered]@{
    instance_id = $placement.instance_id
    created_at = $placement.created_at
    native_config_sha256 = File-Digest $native
    database = Database-Fingerprint
    install_id_sha256 = File-Digest (Join-Path $profile 'oc-install-id')
    device_sessions_sha256 = File-Digest (Join-Path $profile 'oc-device-sessions.json')
  }
}

function Assert-Preserved($Expected) {
  $actual = State-Fingerprint
  $checks = [ordered]@{}
  foreach ($name in @('instance_id', 'created_at', 'native_config_sha256',
      'install_id_sha256', 'device_sessions_sha256')) {
    $checks[$name] = $actual[$name] -eq $Expected[$name]
  }
  $checks.database_exists = $actual.database.bytes -gt 0
  $checks.database_integrity = $actual.database.quick_check -eq 'ok'
  $regressions = @()
  foreach ($property in $Expected.database.durable_counts.PSObject.Properties) {
    $after = $actual.database.durable_counts.PSObject.Properties[$property.Name]
    if ($null -eq $after -or [int64]$after.Value -lt [int64]$property.Value) {
      $regressions += $property.Name
    }
  }
  $checks.database_durable_rows = $regressions.Count -eq 0
  return [ordered]@{
    ok = $checks.Values -notcontains $false
    checks = $checks
    database = [ordered]@{
      before_bytes = $Expected.database.bytes
      after_bytes = $actual.database.bytes
      durable_regressions = $regressions
    }
  }
}

function Install-Nsis([string] $Path) {
  $process = Start-Process -FilePath $Path -ArgumentList @('/S', '/currentuser', "/D=$script:InstallRoot") -Wait -PassThru
  if ($process.ExitCode -ne 0) { throw "NSIS installer exited $($process.ExitCode)." }
  if (-not (Test-Path -LiteralPath (Join-Path $script:InstallRoot 'OC.exe') -PathType Leaf)) {
    throw 'NSIS completed without installing OC.exe.'
  }
}

function Configure-Runtime([string] $Runtime) {
  foreach ($name in @('PYTHONHOME', 'PYTHONPATH', 'PYTHONSTARTUP', 'PYTHONUSERBASE', 'PYTHONSAFEPATH',
      'PYTHONEXECUTABLE', 'PYTHONINSPECT', 'VIRTUAL_ENV', 'CONDA_PREFIX')) {
    Remove-Item "Env:$name" -ErrorAction SilentlyContinue
  }
  $env:PYTHONPATH = [string]::Join(';', @(
    (Join-Path $Runtime 'facade'), (Join-Path $Runtime 'product'), (Join-Path $Runtime 'envs\core')
  ))
  $env:PYTHONNOUSERSITE = '1'
  $env:PYTHONDONTWRITEBYTECODE = '1'
  $env:PYTHONUTF8 = '1'
  $env:OC_NATIVE_RUNTIME = $Runtime
}

function Invoke-Runtime([string] $Runtime, [string] $Action) {
  Configure-Runtime $Runtime
  $request = @{ action = $Action; input = @{}; stateRoot = $script:StateDirectory } | ConvertTo-Json -Compress
  $output = $request | & (Join-Path $Runtime 'python\python.exe') -s -m desktop.runtime
  if ($LASTEXITCODE -ne 0) { throw "OC runtime action $Action exited $LASTEXITCODE." }
  $response = $output | ConvertFrom-Json
  if ($response.ok -ne $true) { throw "OC runtime action $Action did not confirm success." }
  return $response.result
}

function Assert-Installed([string] $Version, [string] $ExpectedRelease, [bool] $AllowUnsigned) {
  $application = Join-Path $script:InstallRoot 'OC.exe'
  $actualVersion = (Get-Item -LiteralPath $application).VersionInfo.ProductVersion
  if (-not $actualVersion.StartsWith("$Version.", [StringComparison]::Ordinal) -and $actualVersion -ne $Version) {
    throw "Installed OC version $actualVersion differs from $Version."
  }
  $installedSignature = Get-AuthenticodeSignature -LiteralPath $application
  if ($installedSignature.Status -ne [System.Management.Automation.SignatureStatus]::Valid -and
      (-not $AllowUnsigned -or $installedSignature.Status -ne [System.Management.Automation.SignatureStatus]::NotSigned)) {
    throw "Installed OC Authenticode status is $($installedSignature.Status)."
  }
  $runtime = Join-Path $script:InstallRoot 'resources\runtime'
  $manifest = Get-Content -LiteralPath (Join-Path $runtime 'runtime.json') -Raw | ConvertFrom-Json
  if ($manifest.schema -ne 'contextoctopus.native-bundle/1' -or
      [string]$manifest.release_id -notmatch '^[0-9A-Za-z][0-9A-Za-z.-]{2,119}$') {
    throw 'Installed runtime identity is invalid.'
  }
  if ($ExpectedRelease -and $manifest.release_id -ne $ExpectedRelease) {
    throw 'Installed runtime release differs from the rollback baseline.'
  }
  $status = Invoke-Runtime $runtime 'status'
  if ($null -ne $status.mode -and $status.mode -notin @('create', 'join')) {
    throw 'Installed OC returned an invalid placement mode.'
  }
  $serverSchema = $null
  $apiContract = $null
  if ($status.mode -eq 'create') {
    $status = Invoke-Runtime $runtime 'start'
    if ($status.phase -notin @('ready', 'authorization-required')) {
      throw 'Installed local OC did not reach a healthy onboarding state.'
    }
    $server = Invoke-RestMethod -Uri 'http://127.0.0.1:8787/v1/server-info' -TimeoutSec 15
    if ($server.schema -ne 'oc.server-info/1' -or $server.api_contract -ne 1) {
      throw 'Installed OC server contract is unhealthy.'
    }
    $serverSchema = $server.schema
    $apiContract = $server.api_contract
    $null = Invoke-Runtime $runtime 'stop'
  }
  return [ordered]@{
    ok = $true
    app_version = $actualVersion
    runtime_release = $manifest.release_id
    authenticode = $installedSignature.Status.ToString()
    mode = $status.mode
    phase = $status.phase
    server_schema = $serverSchema
    api_contract = $apiContract
  }
}

function Resume-Installed([string] $Argument) {
  $runtime = Join-Path $script:InstallRoot 'resources\runtime'
  $runtimeFailure = $null
  try {
    $status = Invoke-Runtime $runtime 'status'
    if ($status.mode -eq 'create') { $null = Invoke-Runtime $runtime 'start' }
  } catch { $runtimeFailure = $_.Exception.Message }
  $arguments = @($Argument)
  if ($CustomStateRoot) {
    $arguments += ('"--oc-state-root={0}"' -f $script:StateDirectory)
  }
  Start-Process -FilePath (Join-Path $script:InstallRoot 'OC.exe') -ArgumentList $arguments
  if ($runtimeFailure) { throw "OC Client reopened, but its local runtime did not resume: $runtimeFailure" }
}

$planFile = Owned-File $PlanPath 'Update plan'
$plan = Get-Content -LiteralPath $planFile -Raw | ConvertFrom-Json
Assert-ExactProperties $plan @(
  'schema', 'installer', 'sha256', 'expected_app_version', 'rollback_installer',
  'rollback_sha256', 'expected_rollback_app_version', 'expected_rollback_runtime_release',
  'install_directory', 'state_root', 'parent_pid', 'receipt_path', 'handoff_path',
  'handoff_nonce', 'launch_path', 'custom_state_root', 'allow_unsigned_private_candidate',
  'allow_unsigned_private_rollback', 'inject_post_install_health_failure'
) 'Update plan'
if ($plan.schema -ne 'oc.windows-client-update-plan/1' -or
    [string]$plan.sha256 -notmatch '^[a-fA-F0-9]{64}$' -or
    [string]$plan.rollback_sha256 -notmatch '^[a-fA-F0-9]{64}$' -or
    [string]$plan.expected_app_version -notmatch '^\d+\.\d+\.\d+$' -or
    [string]$plan.expected_rollback_app_version -notmatch '^\d+\.\d+\.\d+$' -or
    [string]$plan.handoff_nonce -notmatch '^[a-f0-9]{64}$' -or
    [int64]$plan.parent_pid -lt 1 -or [int64]$plan.parent_pid -gt 2147483647) {
  throw 'Update plan identity is invalid.'
}
foreach ($name in @('custom_state_root', 'allow_unsigned_private_candidate',
    'allow_unsigned_private_rollback', 'inject_post_install_health_failure')) {
  if ($plan.$name -isnot [bool]) { throw "Update plan $name must be Boolean." }
}
$Installer = [string]$plan.installer
$Sha256 = [string]$plan.sha256
$ExpectedAppVersion = [string]$plan.expected_app_version
$RollbackInstaller = [string]$plan.rollback_installer
$RollbackSha256 = [string]$plan.rollback_sha256
$ExpectedRollbackAppVersion = [string]$plan.expected_rollback_app_version
$ExpectedRollbackRuntimeRelease = [string]$plan.expected_rollback_runtime_release
$InstallDirectory = [string]$plan.install_directory
$StateRoot = [string]$plan.state_root
$ParentPid = [int]$plan.parent_pid
$ReceiptPath = [string]$plan.receipt_path
$HandoffPath = [string]$plan.handoff_path
$HandoffNonce = [string]$plan.handoff_nonce
$LaunchPath = [string]$plan.launch_path
$CustomStateRoot = [bool]$plan.custom_state_root
$AllowUnsignedPrivateCandidate = [bool]$plan.allow_unsigned_private_candidate
$AllowUnsignedPrivateRollback = [bool]$plan.allow_unsigned_private_rollback
$InjectPostInstallHealthFailure = [bool]$plan.inject_post_install_health_failure

$script:InstallRoot = Full-LocalPath $InstallDirectory 'Install directory'
$script:StateDirectory = Full-LocalPath $StateRoot 'State root'
$script:ReceiptFile = Full-LocalPath $ReceiptPath 'Receipt path'
$script:HandoffFile = Full-LocalPath $HandoffPath 'Handoff path'
$script:LaunchFile = Full-LocalPath $LaunchPath 'Launch evidence path'
$homeRoot = (Full-LocalPath $env:USERPROFILE 'User profile').TrimEnd('\')
if ($script:InstallRoot.TrimEnd('\') -eq $homeRoot -or $script:StateDirectory.TrimEnd('\') -eq $homeRoot) {
  throw 'OC update cannot own the whole user profile.'
}
if (-not (Test-Path -LiteralPath $script:InstallRoot -PathType Container) -or
    -not (Test-Path -LiteralPath $script:StateDirectory -PathType Container)) {
  throw 'OC install and state directories must already exist.'
}
if (Test-Path -LiteralPath $script:ReceiptFile) {
  $existingReceipt = Get-Item -LiteralPath $script:ReceiptFile -Force
  if ($existingReceipt.Attributes -band [IO.FileAttributes]::ReparsePoint) {
    throw 'Receipt path must not be a link.'
  }
}

$candidate = Owned-File $Installer 'Installer'
$rollback = Owned-File $RollbackInstaller 'Rollback installer'
$receipt = [ordered]@{
  schema = 'oc.windows-client-update/2'
  observed_at = (Get-Date).ToUniversalTime().ToString('o')
  status = 'started'
  candidate = [ordered]@{
    filename = [IO.Path]::GetFileName($candidate)
    sha256 = $Sha256.ToLowerInvariant()
    app_version = $ExpectedAppVersion
    runtime_release = $null
    authenticode = $null
  }
  rollback = [ordered]@{
    filename = [IO.Path]::GetFileName($rollback)
    sha256 = $RollbackSha256.ToLowerInvariant()
    app_version = $ExpectedRollbackAppVersion
    runtime_release = $ExpectedRollbackRuntimeRelease
    authenticode = $null
  }
  preserved = $null
  health = $null
  failure = $null
}
Write-Receipt $receipt
Write-Handoff

$baseline = $null
$mutationStarted = $false
try {
  $deadline = (Get-Date).AddSeconds(60)
  do {
    $parent = Get-Process -Id $ParentPid -ErrorAction SilentlyContinue
    if ($null -eq $parent) { break }
    Start-Sleep -Milliseconds 250
  } while ((Get-Date) -lt $deadline)
  if ($null -ne (Get-Process -Id $ParentPid -ErrorAction SilentlyContinue)) {
    throw 'OC did not exit before the update deadline.'
  }

  $securityModule = Join-Path $PSHOME 'Modules\Microsoft.PowerShell.Security\Microsoft.PowerShell.Security.psd1'
  Import-Module -Name $securityModule -ErrorAction Stop
  $candidateSignature = Assert-Artifact $candidate $Sha256 'Candidate installer' $AllowUnsignedPrivateCandidate
  $rollbackSignature = Assert-Artifact $rollback $RollbackSha256 'Rollback installer' $AllowUnsignedPrivateRollback
  $receipt.candidate.authenticode = $candidateSignature
  $receipt.rollback.authenticode = $rollbackSignature
  Write-Receipt $receipt

  Stop-Installed $true
  $baseline = State-Fingerprint
  $mutationStarted = $true
  Install-Nsis $candidate
  $receipt.health = Assert-Installed $ExpectedAppVersion '' $AllowUnsignedPrivateCandidate
  $receipt.candidate.runtime_release = $receipt.health.runtime_release
  if ($InjectPostInstallHealthFailure) { throw 'Injected client update post-install health failure.' }
  $receipt.preserved = Assert-Preserved $baseline
  if (-not $receipt.preserved.ok) { throw 'OC identity, database or device-session preservation check failed.' }
  $receipt.status = 'accepted'
  Write-Receipt $receipt
  Resume-Installed '--updated'
  $receipt | ConvertTo-Json -Depth 8 -Compress
  exit 0
} catch {
  $receipt.failure = Failure-Text $_.Exception.Message
  if (-not $mutationStarted) {
    $receipt.status = 'failed'
    Write-Receipt $receipt
    try { Resume-Installed '--update-failed' } catch {
      $receipt.failure = Failure-Text "$($receipt.failure) Resume: $($_.Exception.Message)"
      Write-Receipt $receipt
    }
    $receipt | ConvertTo-Json -Depth 8 -Compress
    exit 1
  }
  try {
    Stop-Installed $false
    Install-Nsis $rollback
    $receipt.health = Assert-Installed $ExpectedRollbackAppVersion $ExpectedRollbackRuntimeRelease $AllowUnsignedPrivateRollback
    $receipt.preserved = Assert-Preserved $baseline
    if (-not $receipt.preserved.ok) { throw 'OC identity, database or device-session preservation check failed.' }
    $receipt.status = 'rolled-back'
    Write-Receipt $receipt
    Resume-Installed '--update-rolled-back'
    $receipt | ConvertTo-Json -Depth 8 -Compress
    exit 2
  } catch {
    $receipt.status = 'rollback-failed'
    $receipt.failure = Failure-Text "$($receipt.failure) Rollback: $($_.Exception.Message)"
    Write-Receipt $receipt
    $existing = Join-Path $script:InstallRoot 'OC.exe'
    if (Test-Path -LiteralPath $existing -PathType Leaf) {
      Start-Process -FilePath $existing -ArgumentList '--update-failed' -ErrorAction SilentlyContinue
    }
    $receipt | ConvertTo-Json -Depth 8 -Compress
    exit 1
  }
}
