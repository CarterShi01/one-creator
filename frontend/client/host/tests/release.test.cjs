"use strict";

const { test } = require("node:test");
const assert = require("node:assert/strict");
const releaseGate = require("../scripts/release-gate.cjs");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { verifierDirectory } = require("../scripts/seal-release-verifier.cjs");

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
  assert(nsis.includes('$INSTDIR\\${APP_EXECUTABLE_FILENAME}" --prepare-uninstall'),
    "uninstall must enter through the installed, signed application");
  assert.doesNotMatch(nsis, /oc-runtime\.exe/,
    "uninstall must not reference a legacy executable absent from native bundles");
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
    assert.equal(config.afterPack, undefined);
    assert.equal(config.mac.signIgnore, undefined);
  } finally {
    delete require.cache[configPath];
    if (previous === undefined) delete process.env.OC_DESKTOP_RELEASE;
    else process.env.OC_DESKTOP_RELEASE = previous;
  }
});

function writeRuntime(directory, manifest) {
  for (const part of ["python", "product", "facade", path.join("envs", "core")]) {
    fs.mkdirSync(path.join(directory, part), { recursive: true });
  }
  const library = Buffer.from("native product library");
  const sha256 = require("node:crypto").createHash("sha256").update(library).digest("hex");
  fs.writeFileSync(path.join(directory, "product", "_oc_native.so"), library);
  fs.writeFileSync(path.join(directory, "product", "product-protection.json"), JSON.stringify({
    schema: "contextoctopus.product-protection/1", library: { file: "_oc_native.so", sha256 },
  }));
  fs.writeFileSync(path.join(directory, "runtime.json"), JSON.stringify({
    schema: "contextoctopus.native-bundle/1", release_id: "1.2.3-abcdefabcdef",
    official_home: "https://oc.enjoyapier.cloud", web: true,
    protection: { library: { file: "_oc_native.so", sha256 } }, ...manifest,
  }));
}

test("the packaged runtime manifest is verified in place", () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "oc-verifier-seal-test-"));
  try {
    const directory = path.join(root, "runtime");
    writeRuntime(directory, {});
    assert.equal(releaseGate.verifyReleaseMetadata(directory).release_id, "1.2.3-abcdefabcdef");
    assert.equal(verifierDirectory({ electronPlatformName: "win32", appOutDir: root }),
      path.join(root, "resources", "runtime"));
    assert.equal(verifierDirectory({ electronPlatformName: "darwin", appOutDir: root }),
      path.join(root, "OC.app", "Contents", "Resources", "runtime"));
  } finally { fs.rmSync(root, { recursive: true }); }
});

test("a runtime that ships Python source or another library is not releasable", () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "oc-release-protection-test-"));
  try {
    const directory = path.join(root, "runtime");
    writeRuntime(directory, { protection: null });
    assert.throws(() => releaseGate.verifyReleaseMetadata(directory), /built protected/);
    writeRuntime(directory, {});
    fs.mkdirSync(path.join(directory, "product", "oc_app"));
    fs.writeFileSync(path.join(directory, "product", "oc_app", "leak.py"), "secret = 1\n");
    assert.throws(() => releaseGate.verifyReleaseMetadata(directory), /Python source was packaged/);
    fs.rmSync(path.join(directory, "product", "oc_app"), { recursive: true });
    assert.equal(releaseGate.verifyReleaseMetadata(directory).release_id, "1.2.3-abcdefabcdef");
    fs.appendFileSync(path.join(directory, "product", "_oc_native.so"), "patched");
    assert.throws(() => releaseGate.verifyReleaseMetadata(directory), /does not match its protection receipt/);
  } finally { fs.rmSync(root, { recursive: true }); }
});

test("an unapproved account origin or incomplete runtime is rejected", () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "oc-release-trust-test-"));
  try {
    const directory = path.join(root, "runtime");
    writeRuntime(directory, { official_home: "https://evil.example" });
    assert.throws(() => releaseGate.verifyReleaseMetadata(directory), /approved HTTPS account-service origin/);
    writeRuntime(directory, {});
    fs.rmSync(path.join(directory, "envs", "core"), { recursive: true });
    assert.throws(() => releaseGate.verifyReleaseMetadata(directory), /incomplete/);
  } finally { fs.rmSync(root, { recursive: true }); }
});
