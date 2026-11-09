"use strict";

const { test } = require("node:test");
const assert = require("node:assert/strict");
const { createHash } = require("node:crypto");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { exportOwnedRelease } = require("../scripts/export-owned-release.cjs");

function sha256(value) {
  return createHash("sha256").update(value).digest("hex");
}

test("operator-owned native export binds one signed artifact, source and verification evidence", () => {
  const temp = fs.mkdtempSync(path.join(os.tmpdir(), "oc-owned-export-test-"));
  try {
    const root = path.join(temp, "desktop");
    fs.mkdirSync(path.join(root, "dist"), { recursive: true });
    fs.mkdirSync(path.join(root, "release-inputs"), { recursive: true });
    fs.mkdirSync(path.join(root, "test-results", "release-candidate"), { recursive: true });
    fs.writeFileSync(path.join(root, "package.json"), JSON.stringify({ version: "1.2.3" }));
    const bytes = Buffer.from("signed-windows-fixture");
    const filename = "OC-1.2.3-win-x64.exe";
    fs.writeFileSync(path.join(root, "dist", filename), bytes);
    const receipt = {
      schema: "oc.desktop-release-artifact/1", verified_at: "2026-11-09T00:00:00.000Z",
      version: "1.2.3", target: "windows:x64", filename, size: bytes.length, sha256: sha256(bytes),
      release_trust: "embedded-contextoctopus-ed25519-public-key", security: {
        installer_authenticode: { status: "Valid", subject: "CN=Fixture", thumbprint: "AA" },
        installed_executable_authenticode: { status: "Valid", subject: "CN=Fixture", thumbprint: "AA" },
        mark_of_the_web: false,
      },
    };
    fs.writeFileSync(path.join(root, "test-results", "release-candidate", "windows-x64.json"), JSON.stringify(receipt));
    fs.writeFileSync(path.join(root, "release-inputs", "receipt.json"), "{}\n");
    fs.writeFileSync(path.join(root, "release-inputs", "personal-release-verification.json"), "{}\n");
    const sourceSha = "a".repeat(40);
    const destination = path.join(temp, "handoff");
    const handoff = exportOwnedRelease({
      env: { OC_DESKTOP_OWNED_EXPORT_DIR: destination }, root, platform: "win32", arch: "x64",
      sourceVerifier: () => ({ authority: "operator-owned", sourceSha, sourceRef: "refs/heads/master" }),
    });
    assert.equal(handoff.source_sha, sourceSha);
    assert.equal(handoff.artifact.sha256, sha256(bytes));
    assert.deepEqual(fs.readdirSync(destination).sort(), [filename, "handoff.json", "native-verification.json",
      "personal-release-inputs.json", "personal-release-verification.json"].sort());
    assert.throws(() => exportOwnedRelease({
      env: { OC_DESKTOP_OWNED_EXPORT_DIR: destination }, root, platform: "win32", arch: "x64",
      sourceVerifier: () => ({ authority: "operator-owned", sourceSha, sourceRef: "refs/heads/master" }),
    }), /must not exist/);
    fs.writeFileSync(path.join(root, "dist", filename), "changed");
    assert.throws(() => exportOwnedRelease({
      env: { OC_DESKTOP_OWNED_EXPORT_DIR: path.join(temp, "changed") }, root, platform: "win32", arch: "x64",
      sourceVerifier: () => ({ authority: "operator-owned", sourceSha, sourceRef: "refs/heads/master" }),
    }));
  } finally { fs.rmSync(temp, { recursive: true }); }
});
