"use strict";

const assert = require("node:assert/strict");
const { spawnSync } = require("node:child_process");
const { createHash } = require("node:crypto");
const fs = require("node:fs");
const path = require("node:path");

function verifierDirectory(context) {
  return context.electronPlatformName === "darwin"
    ? path.join(context.appOutDir, "OC.app", "Contents", "Resources", "runtime", "oc-runtime")
    : path.join(context.appOutDir, "resources", "runtime", "oc-runtime");
}

function digest(file) {
  return createHash("sha256").update(fs.readFileSync(file)).digest("hex");
}

function updateManifestDigest(directory, platform = process.platform) {
  const verifier = path.join(directory, "tools", platform === "win32" ? "cosign.exe" : "cosign");
  const manifestPath = path.join(directory, "personal-release.json");
  assert(fs.lstatSync(verifier).isFile() && !fs.lstatSync(verifier).isSymbolicLink(), "Packaged verifier is not an owned regular file.");
  assert(fs.lstatSync(manifestPath).isFile() && !fs.lstatSync(manifestPath).isSymbolicLink(), "Packaged release metadata is not an owned regular file.");
  const manifest = JSON.parse(fs.readFileSync(manifestPath, "utf8"));
  const publicFields = new Set(["releaseUrl", "cosignSha256", "installerImage", "installerVersion", "officialHome"]);
  assert(!Object.keys(manifest).some((key) => !publicFields.has(key)), "Packaged release metadata contains a non-public field.");
  manifest.cosignSha256 = digest(verifier);
  fs.writeFileSync(manifestPath, `${JSON.stringify(manifest, null, 2)}\n`, { mode: 0o600 });
  return { verifier, manifestPath, sha256: manifest.cosignSha256 };
}

function native(file, args) {
  const result = spawnSync(file, args, { encoding: "utf8", windowsHide: true, shell: false, timeout: 120000 });
  assert(!result.error, `${path.basename(file)} could not start: ${result.error?.message}`);
  assert.equal(result.status, 0, `${path.basename(file)} failed while sealing the packaged verifier: ${(result.stderr || result.stdout).trim()}`);
  return result.stdout.trim();
}

async function signMacVerifier(context, verifier) {
  const packager = context.packager;
  const config = packager.platformSpecificBuildOptions;
  const signingInfo = await packager.codeSigningInfo.value;
  const identity = await packager.helper.findSigningIdentity(false, false, config.identity, signingInfo.keychainFile, config);
  assert(identity, "No Developer ID Application identity is available for the bundled verifier.");
  const signer = identity.hash || identity.name;
  assert(signer, "Developer ID Application identity has no usable selector.");
  const args = ["--force", "--options", "runtime", "--timestamp", "--sign", signer];
  if (signingInfo.keychainFile) args.push("--keychain", signingInfo.keychainFile);
  args.push(verifier);
  native("/usr/bin/codesign", args);
  native("/usr/bin/codesign", ["--verify", "--strict", "--verbose=2", verifier]);
}

async function sealReleaseVerifier(context) {
  if (process.env.OC_DESKTOP_RELEASE !== "1") return;
  assert(["win32", "darwin"].includes(context.electronPlatformName), "Production verifier sealing requires Windows or macOS.");
  const directory = verifierDirectory(context);
  const verifier = path.join(directory, "tools", context.electronPlatformName === "win32" ? "cosign.exe" : "cosign");
  if (context.electronPlatformName === "darwin") await signMacVerifier(context, verifier);
  const sealed = updateManifestDigest(directory, context.electronPlatformName);
  console.log(`Sealed packaged ${path.basename(sealed.verifier)} at SHA-256 ${sealed.sha256}.`);
}

module.exports = sealReleaseVerifier;
module.exports.digest = digest;
module.exports.signMacVerifier = signMacVerifier;
module.exports.updateManifestDigest = updateManifestDigest;
module.exports.verifierDirectory = verifierDirectory;
