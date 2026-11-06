"use strict";

// CI-EPHEMERAL-ONLY, disposable Windows VM/profile; never run on a shared PC.
// PowerShell:
// $env:CI="true"; $env:OC_DESKTOP_LIFECYCLE_CI="ephemeral-only"
// node desktop\lifecycle-tests\windows.cjs <initial.exe> <upgraded.exe>
// The upgrade artifact must have a different app version. Both must include
// installer/lifecycle.nsh and the current bundled runtime.
const {
  assert, fs, path, guard, artifact, native, fixture, checkMarker,
  putReplacementFixture, checkReplacementFixture, removeReplacementFixture, firstWindow,
} = require("./common.cjs");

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
      throw 'An OC process is already running; refusing native lifecycle operations.'
    }
  `]);
}

function schemeCommand() {
  return native("powershell.exe", ["-NoLogo", "-NoProfile", "-NonInteractive", "-Command",
    "if (Test-Path -LiteralPath 'HKCU:\\Software\\Classes\\contextoctopus\\shell\\open\\command') { (Get-Item -LiteralPath 'HKCU:\\Software\\Classes\\contextoctopus\\shell\\open\\command').GetValue('') }"]);
}

async function main() {
  guard("win32");
  const initial = artifact(process.argv[2], ".exe");
  const upgrade = artifact(process.argv[3], ".exe");
  assert.equal(process.argv.length, 4, "Usage: windows.cjs <initial.exe> <upgraded.exe>");
  ensureNoInstalledOC();
  assert.equal(schemeCommand(), "", "Existing URI handler; disposable CI profile required.");
  const work = fixture();
  console.log(`Native Windows lifecycle fixture: ${work.root}`);
  const appDir = path.join(work.root, "app");
  assert(!/\s/.test(appDir), "NSIS /D requires an unquoted final argument; use a CI TEMP path without spaces.");
  const executable = path.join(appDir, "OC.exe");
  const uninstall = path.join(appDir, "Uninstall OC.exe");
  const env = {
    ...process.env, OC_DESKTOP_LIFECYCLE_STATE_ROOT: work.stateRoot,
  };
  const install = (file) => {
    native(file, ["/S", "/currentuser", `/D=${appDir}`], { env });
    assert(fs.existsSync(executable), "NSIS did not install OC.exe into the fresh directory.");
    assert(fs.existsSync(uninstall), "NSIS did not install its uninstaller.");
    assert.equal(schemeCommand(), `"${executable}" -- "%1"`, "NSIS did not register the installed OC URI handler.");
    checkMarker(work);
  };
  install(initial);
  console.log("Lifecycle stage: initial packaged launch");
  const originalVersion = await firstWindow(executable, work);

  putReplacementFixture(work);
  install(initial);
  checkReplacementFixture(work);
  removeReplacementFixture(work);
  console.log("Lifecycle stage: same-version reinstall packaged launch");
  assert.equal(await firstWindow(executable, work), originalVersion, "Same-version reinstall changed app version.");

  putReplacementFixture(work);
  install(upgrade);
  checkReplacementFixture(work);
  removeReplacementFixture(work);
  console.log("Lifecycle stage: upgraded packaged launch");
  const upgradedVersion = await firstWindow(executable, work, { prepare: true });
  assert.notEqual(upgradedVersion, originalVersion, "Provide a genuinely versioned upgrade artifact.");

  // Run a copy exactly as the NSIS installer does, so we can wait for completion
  // and the installed uninstaller itself can be deleted without self-copy races.
  const runner = path.join(work.root, "uninstaller-fixture.exe");
  fs.copyFileSync(uninstall, runner);
  const uninstallArgs = ["/S", "/currentuser", `_?=${appDir}`];
  putReplacementFixture(work);
  native(runner, uninstallArgs, { env, expectFailure: true });
  assert(fs.existsSync(executable), "Unsafe cleanup deleted the application.");
  assert(fs.existsSync(uninstall), "Unsafe cleanup deleted the uninstaller.");
  assert.equal(schemeCommand(), `"${executable}" -- "%1"`, "Unsafe cleanup removed the installed URI handler.");
  checkReplacementFixture(work);
  removeReplacementFixture(work);

  native(runner, uninstallArgs, { env });
  assert(!fs.existsSync(executable), "Uninstall left the product executable installed.");
  assert(!fs.existsSync(uninstall), "Uninstall left the installed uninstaller behind.");
  assert.equal(schemeCommand(), "", "Uninstall left its owned URI handler registered.");
  checkMarker(work);
  ensureNoInstalledOC();
  console.log(`PASS: native NSIS install, packaged GUI, reinstall ${originalVersion}, upgrade ${upgradedVersion}, blocked unsafe uninstall, binary removal and data preservation.`);
  fs.rmSync(work.root, { recursive: true });
}

main().catch((error) => {
  console.error(`FAIL: native Windows lifecycle: ${error.message}`);
  process.exitCode = 1;
});
