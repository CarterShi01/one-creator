"use strict";

const { spawnSync } = require("node:child_process");
const {
  assert, fs, os, path, guard, native, fixture, checkMarker, firstWindow,
} = require("./common.cjs");

function probe(file, args) {
  const result = spawnSync(file, args, { encoding: "utf8", windowsHide: true, shell: false, timeout: 60000 });
  assert(!result.error, `${path.basename(file)} native-acquisition probe failed to start: ${result.error?.message}`);
  return { status: result.status, stdout: result.stdout.trim(), stderr: result.stderr.trim() };
}

function extractApplication(artifact, work) {
  const stage = path.join(work.root, "acquired");
  fs.mkdirSync(stage);
  if (artifact.toLowerCase().endsWith(".zip")) {
    native("/usr/bin/ditto", ["-x", "-k", artifact, stage]);
  } else {
    const mount = path.join(work.root, "mount");
    fs.mkdirSync(mount);
    native("/usr/bin/hdiutil", ["attach", "-readonly", "-nobrowse", "-noautoopen", "-mountpoint", mount, artifact]);
    try {
      native("/usr/bin/ditto", [path.join(mount, "OC.app"), path.join(stage, "OC.app")]);
    } finally {
      native("/usr/bin/hdiutil", ["detach", mount]);
      fs.rmdirSync(mount);
    }
  }
  const app = path.join(stage, "OC.app");
  assert(fs.lstatSync(app).isDirectory(), "Public Mac artifact does not contain OC.app.");
  assert(fs.existsSync(path.join(app, "Contents", "MacOS", "OC")), "Public Mac artifact is missing its native executable.");
  return app;
}

function inspectSecurity(artifact, app, requireSigned) {
  const artifactQuarantine = probe("/usr/bin/xattr", ["-p", "com.apple.quarantine", artifact]);
  const appQuarantine = probe("/usr/bin/xattr", ["-p", "com.apple.quarantine", app]);
  const identity = probe("/usr/bin/codesign", ["-dv", "--verbose=4", app]);
  const authorities = identity.stderr.split("\n").filter((line) => line.startsWith("Authority=")).map((line) => line.slice("Authority=".length));
  const result = {
    artifact_quarantine: artifactQuarantine.status === 0,
    installed_app_quarantine: appQuarantine.status === 0,
    authorities, codesign: false, gatekeeper: false, notarization_ticket: false,
  };
  if (!requireSigned) return result;
  native("/usr/bin/codesign", ["--verify", "--deep", "--strict", "--verbose=2", app]);
  result.codesign = true;
  native("/usr/sbin/spctl", ["--assess", "--type", "execute", "--verbose=2", app]);
  result.gatekeeper = true;
  native("/usr/bin/xcrun", ["stapler", "validate", app]);
  result.notarization_ticket = true;
  assert(authorities.some((value) => value.startsWith("Developer ID Application:")), "Signed Mac app has no Developer ID Application authority.");
  return result;
}

async function runPublicMacArtifact(artifact, { requireSigned = true } = {}) {
  guard("darwin");
  const installedApp = "/Applications/OC.app";
  assert(!fs.existsSync(installedApp), "Existing /Applications/OC.app; use a disposable native runner.");
  assert.notEqual(probe("/usr/bin/pgrep", ["-x", "OC"]).status, 0, "An OC process is already running.");
  const work = fixture();
  console.log(`Public macOS native fixture: ${work.root}`);
  const extractedApp = extractApplication(artifact, work);
  native("/usr/bin/ditto", [extractedApp, installedApp]);
  assert(fs.existsSync(path.join(installedApp, "Contents", "MacOS", "OC")), "Public Mac artifact was not installed in /Applications.");
  try {
    const security = inspectSecurity(artifact, installedApp, requireSigned);
    const executable = path.join(installedApp, "Contents", "MacOS", "OC");
    const version = await firstWindow(executable, work, { prepare: true });
    fs.rmSync(installedApp, { recursive: true });
    assert(!fs.existsSync(installedApp), "Public OC.app deletion did not remove the product.");
    checkMarker(work);
    assert(!fs.existsSync(path.join(os.homedir(), ".oc")), "Public native acceptance touched the real OC profile.");
    fs.rmSync(work.root, { recursive: true });
    return { version, security, installed: true, first_window: true, uninstalled: true, data_preserved: true };
  } finally {
    if (fs.existsSync(installedApp)) fs.rmSync(installedApp, { recursive: true });
  }
}

module.exports = { extractApplication, inspectSecurity, runPublicMacArtifact };
