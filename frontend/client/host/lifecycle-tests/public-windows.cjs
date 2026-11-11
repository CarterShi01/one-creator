"use strict";

const { spawnSync } = require("node:child_process");
const {
  assert, fs, path, guard, native, fixture, checkMarker, firstWindow,
} = require("./common.cjs");

function powershell(script, artifact) {
  const result = spawnSync("powershell.exe", ["-NoLogo", "-NoProfile", "-NonInteractive", "-Command", script, artifact], {
    encoding: "utf8", windowsHide: true, shell: false, timeout: 60000,
  });
  assert(!result.error, `PowerShell native-acquisition probe failed to start: ${result.error?.message}`);
  return { status: result.status, stdout: result.stdout.trim(), stderr: result.stderr.trim() };
}

function ensureNoInstalledOC() {
  native("powershell.exe", ["-NoLogo", "-NoProfile", "-NonInteractive", "-Command", `
    $ErrorActionPreference = 'Stop'
    $roots = @(
      'HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall',
      'HKLM:\\Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall',
      'HKLM:\\Software\\WOW6432Node\\Microsoft\\Windows\\CurrentVersion\\Uninstall'
    )
    foreach ($root in $roots) {
      if (Test-Path -LiteralPath $root) {
        foreach ($key in Get-ChildItem -LiteralPath $root) {
          $value = Get-ItemProperty -LiteralPath $key.PSPath
          if ($value.DisplayName -eq 'OC') { throw 'Existing registered OC installation; disposable CI profile required.' }
        }
      }
    }
    if (Get-CimInstance Win32_Process -Filter "Name = 'OC.exe'") {
      throw 'An OC process is already running; refusing public native acquisition.'
    }
  `]);
}

function schemeCommand() {
  return native("powershell.exe", ["-NoLogo", "-NoProfile", "-NonInteractive", "-Command",
    "if (Test-Path -LiteralPath 'HKCU:\\Software\\Classes\\contextoctopus\\shell\\open\\command') { (Get-Item -LiteralPath 'HKCU:\\Software\\Classes\\contextoctopus\\shell\\open\\command').GetValue('') }"]);
}

function authenticode(file) {
  const signatureProbe = powershell(`
    $signature = Get-AuthenticodeSignature -LiteralPath $args[0]
    [pscustomobject]@{
      status = [string]$signature.Status
      subject = if ($signature.SignerCertificate) { $signature.SignerCertificate.Subject } else { $null }
      thumbprint = if ($signature.SignerCertificate) { $signature.SignerCertificate.Thumbprint } else { $null }
    } | ConvertTo-Json -Compress
  `, file);
  assert.equal(signatureProbe.status, 0, `Authenticode inspection failed: ${signatureProbe.stderr}`);
  return JSON.parse(signatureProbe.stdout);
}

function inspectSecurity(artifact, executable, requireSigned) {
  const installerSignature = authenticode(artifact);
  const executableSignature = authenticode(executable);
  if (requireSigned) {
    for (const [kind, signature] of [["installer", installerSignature], ["installed executable", executableSignature]]) {
      assert.equal(signature.status, "Valid", `${kind} Authenticode status is ${signature.status}, not Valid.`);
      assert(signature.subject && signature.thumbprint, `Valid ${kind} Authenticode signature has no signer identity.`);
    }
    assert.equal(executableSignature.subject, installerSignature.subject,
      "Installer and installed executable have different Authenticode subjects.");
    assert.equal(executableSignature.thumbprint, installerSignature.thumbprint,
      "Installer and installed executable have different Authenticode thumbprints.");
  }
  const zone = powershell("if (Get-Item -LiteralPath $args[0] -Stream Zone.Identifier -ErrorAction SilentlyContinue) { 'present' } else { 'absent' }", artifact);
  assert.equal(zone.status, 0, `Mark-of-the-Web inspection failed: ${zone.stderr}`);
  return {
    installer_authenticode: installerSignature,
    installed_executable_authenticode: executableSignature,
    mark_of_the_web: zone.stdout === "present",
  };
}

async function runPublicWindowsArtifact(artifact, { requireSigned = true } = {}) {
  guard("win32");
  ensureNoInstalledOC();
  assert.equal(schemeCommand(), "", "Existing OC URI handler; disposable CI profile required.");
  const work = fixture();
  console.log(`Public Windows native fixture: ${work.root}`);
  const appDir = path.join(work.root, "app");
  assert(!/\s/.test(appDir), "NSIS /D requires an unquoted final argument; use a CI TEMP path without spaces.");
  const executable = path.join(appDir, "OC.exe");
  const uninstall = path.join(appDir, "Uninstall OC.exe");
  const env = { ...process.env, OC_DESKTOP_LIFECYCLE_STATE_ROOT: work.stateRoot };

  native(artifact, ["/S", "/currentuser", `/D=${appDir}`], { env });
  assert(fs.existsSync(executable), "Public NSIS installer did not install OC.exe.");
  assert(fs.existsSync(uninstall), "Public NSIS installer did not install its uninstaller.");
  assert.equal(schemeCommand(), `"${executable}" -- "%1"`, "Public installer did not register its owned OC URI handler.");
  const security = inspectSecurity(artifact, executable, requireSigned);
  const version = await firstWindow(executable, work, { prepare: true });

  const runner = path.join(work.root, "public-uninstaller.exe");
  fs.copyFileSync(uninstall, runner);
  native(runner, ["/S", "/currentuser", `_?=${appDir}`], { env });
  assert(!fs.existsSync(executable) && !fs.existsSync(uninstall), "Public uninstall left application binaries installed.");
  assert.equal(schemeCommand(), "", "Public uninstall left its URI handler registered.");
  checkMarker(work);
  ensureNoInstalledOC();
  fs.rmSync(work.root, { recursive: true });
  return { version, security, installed: true, first_window: true, uninstalled: true, data_preserved: true };
}

module.exports = { inspectSecurity, runPublicWindowsArtifact };
