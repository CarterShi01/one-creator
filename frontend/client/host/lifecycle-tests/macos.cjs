"use strict";

// CI-EPHEMERAL-ONLY, disposable macOS VM/profile:
// CI=true OC_DESKTOP_LIFECYCLE_CI=ephemeral-only \
//   node frontend/client/host/lifecycle-tests/macos.cjs <initial.dmg> <upgraded.dmg>
// No chmod, Gatekeeper exception, quarantine stripping or privilege escalation.
// App removal remains ordinary app deletion after the in-app runtime action.
const {
  assert, fs, path, guard, artifact, native, fixture, checkMarker,
  putReplacementFixture, checkReplacementFixture, removeReplacementFixture, firstWindow,
} = require("./common.cjs");

function replaceFromDmg(dmg, work, app) {
  const mount = path.join(work.root, "mount");
  fs.mkdirSync(mount);
  native("/usr/bin/hdiutil", ["attach", "-readonly", "-nobrowse", "-noautoopen",
    "-mountpoint", mount, dmg]);
  try {
    const source = path.join(mount, "OC.app");
    assert(fs.lstatSync(source).isDirectory(), "DMG does not contain OC.app.");
    if (fs.existsSync(app)) fs.rmSync(app, { recursive: true });
    native("/usr/bin/ditto", [source, app]);
    assert(fs.existsSync(path.join(app, "Contents", "MacOS", "OC")),
      "Copied app is missing its native executable.");
  } finally {
    native("/usr/bin/hdiutil", ["detach", mount]);
    fs.rmdirSync(mount);
  }
}

async function main() {
  guard("darwin");
  const initial = artifact(process.argv[2], ".dmg");
  const upgrade = artifact(process.argv[3], ".dmg");
  assert.equal(process.argv.length, 4, "Usage: macos.cjs <initial.dmg> <upgraded.dmg>");
  assert(!fs.existsSync("/Applications/OC.app"), "Existing /Applications/OC.app; use a disposable CI VM.");
  const work = fixture();
  console.log(`Native macOS lifecycle fixture: ${work.root}`);
  const app = path.join(work.root, "OC.app");
  const executable = path.join(app, "Contents", "MacOS", "OC");
  replaceFromDmg(initial, work, app);
  const originalVersion = await firstWindow(executable, work);

  putReplacementFixture(work);
  replaceFromDmg(initial, work, app);
  checkReplacementFixture(work);
  removeReplacementFixture(work);
  assert.equal(await firstWindow(executable, work), originalVersion, "Same-version app replacement changed version.");

  putReplacementFixture(work);
  replaceFromDmg(upgrade, work, app);
  checkReplacementFixture(work);
  removeReplacementFixture(work);
  const upgradedVersion = await firstWindow(executable, work, { prepare: true });
  assert.notEqual(upgradedVersion, originalVersion, "Provide a genuinely versioned upgrade DMG.");
  fs.rmSync(app, { recursive: true });
  assert(!fs.existsSync(app), "Ordinary OC.app deletion did not remove the product.");
  checkMarker(work);
  console.log(`PASS: read-only DMG copy, packaged GUI, reinstall ${originalVersion}, upgrade ${upgradedVersion}, in-app cleanup, app deletion and data preservation.`);
  fs.rmSync(work.root, { recursive: true });
}

main().catch((error) => {
  console.error(`FAIL: native macOS lifecycle: ${error.message}`);
  process.exitCode = 1;
});
