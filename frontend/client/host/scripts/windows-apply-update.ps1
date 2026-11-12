[CmdletBinding()]
param(
  [Parameter(Mandatory = $true)] [string] $Installer,
  [Parameter(Mandatory = $true)] [ValidatePattern('^[a-fA-F0-9]{64}$')] [string] $Sha256,
  [Parameter(Mandatory = $true)] [string] $InstallDirectory,
  [Parameter(Mandatory = $true)] [int] $ParentPid,
  [Parameter(Mandatory = $true)] [string] $ReceiptPath,
  [switch] $AllowUnsignedPrivateCandidate
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$securityModule = Join-Path $PSHOME 'Modules\Microsoft.PowerShell.Security\Microsoft.PowerShell.Security.psd1'
Import-Module -Name $securityModule -ErrorAction Stop

function Full-LocalPath([string] $Value, [string] $Label) {
  if ($Value -notmatch '^[A-Za-z]:[\\/]') { throw "$Label must be an absolute local-drive path." }
  $resolved = [IO.Path]::GetFullPath($Value)
  if ($resolved -eq [IO.Path]::GetPathRoot($resolved)) { throw "$Label cannot be a filesystem root." }
  return $resolved
}

function Write-Receipt([string] $Status, [string] $Failure = '') {
  $receipt = [ordered]@{
    schema = 'oc.windows-client-update/1'
    observed_at = (Get-Date).ToUniversalTime().ToString('o')
    status = $Status
    installer_sha256 = $Sha256.ToLowerInvariant()
    failure = $Failure
  }
  $parent = Split-Path -Parent $script:Receipt
  if (-not (Test-Path -LiteralPath $parent)) { New-Item -ItemType Directory -Path $parent | Out-Null }
  [IO.File]::WriteAllText($script:Receipt, (($receipt | ConvertTo-Json -Compress) + [Environment]::NewLine))
}

function File-Digest([string] $Path) {
  $stream = [IO.File]::OpenRead($Path)
  try {
    $sha = [Security.Cryptography.SHA256]::Create()
    try { return ([BitConverter]::ToString($sha.ComputeHash($stream))).Replace('-', '').ToLowerInvariant() }
    finally { $sha.Dispose() }
  } finally { $stream.Dispose() }
}

$candidate = Full-LocalPath $Installer 'Installer'
$target = Full-LocalPath $InstallDirectory 'Install directory'
$script:Receipt = Full-LocalPath $ReceiptPath 'Receipt path'
$item = Get-Item -LiteralPath $candidate
if ($item.PSIsContainer -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
  throw 'Installer must be one regular, unlinked file.'
}
$actual = File-Digest $candidate
if ($actual -ne $Sha256.ToLowerInvariant()) { throw 'Installer SHA-256 differs from the approved release.' }
$signature = Get-AuthenticodeSignature -LiteralPath $candidate
if ($signature.Status -ne [System.Management.Automation.SignatureStatus]::Valid -and
    (-not $AllowUnsignedPrivateCandidate -or
     $signature.Status -ne [System.Management.Automation.SignatureStatus]::NotSigned)) {
  throw "Installer Authenticode status is $($signature.Status)."
}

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

  $process = Start-Process -FilePath $candidate -ArgumentList @('/S', '/currentuser', "/D=$target") -Wait -PassThru
  if ($process.ExitCode -ne 0) { throw "NSIS installer exited $($process.ExitCode)." }
  $application = Join-Path $target 'OC.exe'
  if (-not (Test-Path -LiteralPath $application -PathType Leaf)) { throw 'Updated OC.exe is missing.' }
  $installed = Get-AuthenticodeSignature -LiteralPath $application
  if ($installed.Status -ne [System.Management.Automation.SignatureStatus]::Valid -and
      (-not $AllowUnsignedPrivateCandidate -or
       $installed.Status -ne [System.Management.Automation.SignatureStatus]::NotSigned)) {
    throw "Installed OC Authenticode status is $($installed.Status)."
  }
  Write-Receipt 'installed'
  Start-Process -FilePath $application -ArgumentList '--updated'
  exit 0
} catch {
  Write-Receipt 'failed' $_.Exception.Message
  $existing = Join-Path $target 'OC.exe'
  if (Test-Path -LiteralPath $existing -PathType Leaf) { Start-Process -FilePath $existing -ArgumentList '--update-failed' }
  exit 1
}
