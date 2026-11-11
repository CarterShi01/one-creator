[CmdletBinding()]
param(
  [Parameter(Mandatory = $true)] [string] $CandidateInstaller,
  [Parameter(Mandatory = $true)] [ValidatePattern('^[a-fA-F0-9]{64}$')] [string] $CandidateSha256,
  [Parameter(Mandatory = $true)] [ValidatePattern('^\d+\.\d+\.\d+$')] [string] $ExpectedAppVersion,
  [Parameter(Mandatory = $true)] [string] $ExpectedRuntimeRelease,
  [Parameter(Mandatory = $true)] [string] $RollbackInstaller,
  [Parameter(Mandatory = $true)] [ValidatePattern('^[a-fA-F0-9]{64}$')] [string] $RollbackSha256,
  [Parameter(Mandatory = $true)] [ValidatePattern('^\d+\.\d+\.\d+$')] [string] $ExpectedRollbackAppVersion,
  [Parameter(Mandatory = $true)] [string] $ExpectedRollbackRuntimeRelease,
  [Parameter(Mandatory = $true)] [string] $InstallDirectory,
  [string] $StateRoot = (Join-Path $env:USERPROFILE '.oc\product'),
  [string] $ReceiptPath = (Join-Path $PSScriptRoot '..\test-results\field-upgrade.json'),
  [switch] $AllowUnsignedPrivateCandidate,
  [switch] $InjectPostInstallHealthFailure
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

function Full-Path([string] $Value) {
  # Windows PowerShell 5.1 runs on .NET Framework and has no
  # Path.IsPathFullyQualified. Field Lab mutation is intentionally limited to
  # an explicit local-drive path; drive-relative and UNC paths are rejected.
  if ($Value -notmatch '^[A-Za-z]:[\\/]') { throw "Field Lab paths must be absolute local-drive paths." }
  return [IO.Path]::GetFullPath($Value)
}

function Owned-File([string] $Value, [string] $Label) {
  $resolved = Full-Path $Value
  $item = Get-Item -LiteralPath $resolved
  if ($item.PSIsContainer -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
    throw "$Label must be one regular, unlinked file."
  }
  return $item.FullName
}

function File-Digest([string] $Path) {
  if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { return $null }
  return (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()
}

function Assert-Artifact([string] $Path, [string] $Digest, [string] $Label) {
  $actual = File-Digest $Path
  if ($actual -ne $Digest.ToLowerInvariant()) { throw "$Label SHA-256 differs from its approved value." }
  $signature = Get-AuthenticodeSignature -LiteralPath $Path
  if ($signature.Status -ne [System.Management.Automation.SignatureStatus]::Valid) {
    if (-not $AllowUnsignedPrivateCandidate -or
        $signature.Status -ne [System.Management.Automation.SignatureStatus]::NotSigned) {
      throw "$Label Authenticode status is $($signature.Status); public or production upgrades require Valid."
    }
  }
  return $signature.Status.ToString()
}

function Stop-Installed([bool] $RequireSafePreparation) {
  $executable = Join-Path $script:InstallRoot 'OC.exe'
  if (Test-Path -LiteralPath $executable -PathType Leaf) {
    try {
      $prepared = Start-Process -FilePath $executable -ArgumentList '--prepare-uninstall' -Wait -PassThru
      if ($prepared.ExitCode -ne 0) { throw "installed OC refused safe preparation ($($prepared.ExitCode))." }
    } catch {
      if ($RequireSafePreparation) { throw }
    }
  }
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
  throw "OC process tree did not stop within 30 seconds."
}

function State-Fingerprint {
  $instance = Join-Path $script:StateDirectory 'instance'
  $native = Join-Path $instance 'config\native.json'
  $placement = Get-Content -LiteralPath $native -Raw | ConvertFrom-Json
  $database = Join-Path $instance 'data\oc\state\oc.db'
  $profile = Join-Path $env:APPDATA 'OC'
  return [ordered]@{
    instance_id = $placement.instance_id
    created_at = $placement.created_at
    native_config_sha256 = File-Digest $native
    database_sha256 = File-Digest $database
    install_id_sha256 = File-Digest (Join-Path $profile 'oc-install-id')
    device_sessions_sha256 = File-Digest (Join-Path $profile 'oc-device-sessions.json')
  }
}

function Assert-Preserved($Expected) {
  $actual = State-Fingerprint
  $checks = [ordered]@{}
  foreach ($name in @('instance_id', 'created_at', 'native_config_sha256', 'database_sha256',
      'install_id_sha256', 'device_sessions_sha256')) {
    $checks[$name] = $actual[$name] -eq $Expected[$name]
  }
  if ($checks.Values -contains $false) {
    throw "OC identity, database or device-session preservation check failed."
  }
  return $checks
}

function Install-Nsis([string] $Installer) {
  $process = Start-Process -FilePath $Installer -ArgumentList @('/S', '/currentuser', "/D=$script:InstallRoot") -Wait -PassThru
  if ($process.ExitCode -ne 0) { throw "NSIS installer exited $($process.ExitCode)." }
  if (-not (Test-Path -LiteralPath (Join-Path $script:InstallRoot 'OC.exe') -PathType Leaf)) {
    throw "NSIS completed without installing OC.exe."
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

function Assert-Installed([string] $Version, [string] $Release, [bool] $InjectFailure) {
  $executable = Join-Path $script:InstallRoot 'OC.exe'
  $actualVersion = (Get-Item -LiteralPath $executable).VersionInfo.ProductVersion
  if (-not $actualVersion.StartsWith("$Version.", [StringComparison]::Ordinal) -and $actualVersion -ne $Version) {
    throw "Installed OC version $actualVersion differs from $Version."
  }
  $installedSignature = Get-AuthenticodeSignature -LiteralPath $executable
  if ($installedSignature.Status -ne [System.Management.Automation.SignatureStatus]::Valid -and
      (-not $AllowUnsignedPrivateCandidate -or
       $installedSignature.Status -ne [System.Management.Automation.SignatureStatus]::NotSigned)) {
    throw "Installed OC Authenticode status is $($installedSignature.Status)."
  }
  $runtime = Join-Path $script:InstallRoot 'resources\runtime'
  $manifest = Get-Content -LiteralPath (Join-Path $runtime 'runtime.json') -Raw | ConvertFrom-Json
  if ($manifest.release_id -ne $Release) { throw "Installed runtime release differs from the approved candidate." }
  $null = Invoke-Runtime $runtime 'start'
  $status = Invoke-Runtime $runtime 'status'
  if ($status.phase -ne 'ready') { throw "Installed OC did not reach ready."
  }
  $server = Invoke-RestMethod -Uri 'http://127.0.0.1:8787/v1/server-info' -TimeoutSec 15
  if ($server.schema -ne 'oc.server-info/1' -or $server.api_contract -ne 1) {
    throw "Installed OC server contract is unhealthy."
  }
  if ($InjectFailure) { throw "Injected Field Lab post-install health failure." }
  $null = Invoke-Runtime $runtime 'stop'
  return [ordered]@{ app_version = $actualVersion; runtime_release = $manifest.release_id;
    authenticode = $installedSignature.Status.ToString();
    phase = $status.phase; server_schema = $server.schema; api_contract = $server.api_contract }
}

function Resume-Installed {
  $runtime = Join-Path $script:InstallRoot 'resources\runtime'
  $null = Invoke-Runtime $runtime 'start'
  Start-Process -FilePath (Join-Path $script:InstallRoot 'OC.exe')
}

function Write-Receipt($Receipt) {
  $parent = Split-Path -Parent $script:ReceiptFile
  if (-not (Test-Path -LiteralPath $parent)) { New-Item -ItemType Directory -Path $parent | Out-Null }
  [IO.File]::WriteAllText($script:ReceiptFile, (($Receipt | ConvertTo-Json -Depth 8) + [Environment]::NewLine))
}

$script:InstallRoot = Full-Path $InstallDirectory
$script:StateDirectory = Full-Path $StateRoot
$script:ReceiptFile = Full-Path $ReceiptPath
$homeRoot = (Full-Path $env:USERPROFILE).TrimEnd('\')
if ($script:InstallRoot.TrimEnd('\') -eq $homeRoot -or $script:StateDirectory.TrimEnd('\') -eq $homeRoot -or
    $script:InstallRoot -eq [IO.Path]::GetPathRoot($script:InstallRoot) -or
    $script:StateDirectory -eq [IO.Path]::GetPathRoot($script:StateDirectory)) {
  throw "Field Lab cannot own a filesystem root or the whole user profile."
}
$candidate = Owned-File $CandidateInstaller 'Candidate installer'
$rollback = Owned-File $RollbackInstaller 'Rollback installer'
$candidateSignature = Assert-Artifact $candidate $CandidateSha256 'Candidate installer'
$rollbackSignature = Assert-Artifact $rollback $RollbackSha256 'Rollback installer'
$receipt = [ordered]@{
  schema = 'oc.windows-field-upgrade/1'
  observed_at = (Get-Date).ToUniversalTime().ToString('o')
  status = 'started'
  candidate = [ordered]@{ filename = [IO.Path]::GetFileName($candidate); sha256 = $CandidateSha256.ToLowerInvariant();
    app_version = $ExpectedAppVersion; runtime_release = $ExpectedRuntimeRelease; authenticode = $candidateSignature }
  rollback = [ordered]@{ filename = [IO.Path]::GetFileName($rollback); sha256 = $RollbackSha256.ToLowerInvariant();
    app_version = $ExpectedRollbackAppVersion; runtime_release = $ExpectedRollbackRuntimeRelease; authenticode = $rollbackSignature }
  install_directory = $script:InstallRoot
  preserved = $null
  health = $null
  failure = $null
}

Stop-Installed $true
$baseline = State-Fingerprint
try {
  Install-Nsis $candidate
  $receipt.health = Assert-Installed $ExpectedAppVersion $ExpectedRuntimeRelease $InjectPostInstallHealthFailure.IsPresent
  $receipt.preserved = Assert-Preserved $baseline
  Resume-Installed
  $receipt.status = 'accepted'
  Write-Receipt $receipt
  $receipt | ConvertTo-Json -Depth 8 -Compress
  exit 0
} catch {
  $receipt.failure = $_.Exception.Message
  Stop-Installed $false
  try {
    Install-Nsis $rollback
    $receipt.health = Assert-Installed $ExpectedRollbackAppVersion $ExpectedRollbackRuntimeRelease $false
    $receipt.preserved = Assert-Preserved $baseline
    Resume-Installed
    $receipt.status = 'rolled-back'
    Write-Receipt $receipt
    $receipt | ConvertTo-Json -Depth 8 -Compress
    exit 2
  } catch {
    $receipt.status = 'rollback-failed'
    $receipt.failure = "$($receipt.failure) Rollback: $($_.Exception.Message)"
    Write-Receipt $receipt
    $receipt | ConvertTo-Json -Depth 8 -Compress
    exit 1
  }
}
