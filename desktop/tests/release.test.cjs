"use strict";

const { test } = require("node:test");
const assert = require("node:assert/strict");
const releaseGate = require("../scripts/release-gate.cjs");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { createHash } = require("node:crypto");
const { updateManifestDigest, verifierDirectory } = require("../scripts/seal-release-verifier.cjs");

test("the effective installer configuration registers the OC scheme on both platforms", () => {
  const config = require("../electron-builder.config.cjs");
  assert.deepEqual(config.protocols, [{ name: "Open OC", schemes: ["contextoctopus"] }]);
  assert.equal(Object.hasOwn(require("../package.json"), "protocols"), false);
  const main = fs.readFileSync(path.join(__dirname, "..", "main.cjs"), "utf8");
  assert.doesNotMatch(main, /setAsDefaultProtocolClient/);
  const nsis = fs.readFileSync(path.join(__dirname, "..", "installer", "lifecycle.nsh"), "utf8");
  assert.match(nsis, /!macro customInstall/);
  assert.match(nsis, /WriteRegStr SHCTX.*URL Protocol/);
  assert(nsis.includes('" -- "%1"'));
  assert.match(nsis, /ReadRegStr \$R5 SHCTX/);
  assert.match(nsis, /\$\{If\} \$R5 ==/);
});

test("developer builds are not mislabeled as production releases", async () => {
  const previous = process.env.OC_DESKTOP_RELEASE;
  try {
    delete process.env.OC_DESKTOP_RELEASE;
    await releaseGate();
    process.env.OC_DESKTOP_RELEASE = "1";
    const signing = process.env.CSC_LINK;
    try {
      delete process.env.CSC_LINK;
      await assert.rejects(releaseGate(), /CSC_LINK/);
    } finally {
      if (signing === undefined) delete process.env.CSC_LINK;
      else process.env.CSC_LINK = signing;
    }
  } finally {
    if (previous === undefined) delete process.env.OC_DESKTOP_RELEASE;
    else process.env.OC_DESKTOP_RELEASE = previous;
  }
});

test("native signing and macOS notarization are required in production configuration", () => {
  const previous = process.env.OC_DESKTOP_RELEASE;
  const configPath = require.resolve("../electron-builder.config.cjs");
  try {
    process.env.OC_DESKTOP_RELEASE = "1";
    delete require.cache[configPath];
    const config = require(configPath);
    assert.equal(config.forceCodeSigning, true);
    assert.equal(config.mac.notarize, true);
    assert.equal(config.afterPack, "./scripts/seal-release-verifier.cjs");
    assert.deepEqual(config.mac.signIgnore, ["/Resources/runtime/oc-runtime/tools/cosign$"]);
  } finally {
    delete require.cache[configPath];
    if (previous === undefined) delete process.env.OC_DESKTOP_RELEASE;
    else process.env.OC_DESKTOP_RELEASE = previous;
  }
});

test("the packaged manifest is sealed to final platform-signed verifier bytes before outer signing", () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "oc-verifier-seal-test-"));
  try {
    const directory = path.join(root, "runtime", "oc-runtime");
    fs.mkdirSync(path.join(directory, "tools"), { recursive: true });
    const verifier = path.join(directory, "tools", "cosign.exe");
    fs.writeFileSync(verifier, "final-platform-signed-verifier");
    fs.writeFileSync(path.join(directory, "personal-release.json"), JSON.stringify({
      releaseUrl: "https://release.example.test/immutable.tar.gz",
      cosignSha256: "0".repeat(64),
      installerImage: `ghcr.io/cartershi01/contextoctopus-personal-installer@sha256:${"a".repeat(64)}`,
      installerVersion: "1.2.3",
      officialHome: "https://oc.enjoyapier.cloud/",
    }));
    const sealed = updateManifestDigest(directory, "win32");
    assert.equal(sealed.sha256, createHash("sha256").update("final-platform-signed-verifier").digest("hex"));
    assert.equal(JSON.parse(fs.readFileSync(sealed.manifestPath, "utf8")).cosignSha256, sealed.sha256);
    assert.equal(verifierDirectory({ electronPlatformName: "win32", appOutDir: root }),
      path.join(root, "resources", "runtime", "oc-runtime"));
    assert.equal(verifierDirectory({ electronPlatformName: "darwin", appOutDir: root }),
      path.join(root, "OC.app", "Contents", "Resources", "runtime", "oc-runtime"));
  } finally { fs.rmSync(root, { recursive: true }); }
});

test("post-sign verifier changes cannot create a release that fails on first install", () => {
  const directory = fs.mkdtempSync(path.join(os.tmpdir(), "oc-verifier-test-"));
  try {
    fs.mkdirSync(path.join(directory, "tools"));
    fs.writeFileSync(path.join(directory, "tools", "COSIGN-LICENSE"), "explicit-license-fixture");
    const verifier = path.join(directory, "tools", "cosign.exe");
    const bytes = Buffer.from("explicit-verifier-fixture");
    fs.writeFileSync(verifier, bytes);
    fs.writeFileSync(path.join(directory, "personal-release.json"), JSON.stringify({
      cosignSha256: createHash("sha256").update(bytes).digest("hex"),
    }));
    releaseGate.verifyPinnedVerifier(directory, "win32");
    fs.appendFileSync(verifier, "changed-by-a-signing-stage");
    assert.throws(() => releaseGate.verifyPinnedVerifier(directory, "win32"), /final OS-signed verifier/);
  } finally { fs.rmSync(directory, { recursive: true }); }
});
