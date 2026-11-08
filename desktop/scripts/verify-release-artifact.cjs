"use strict";

const assert = require("node:assert/strict");
const { createHash } = require("node:crypto");
const fs = require("node:fs");
const path = require("node:path");
const { nativeTarget } = require("../lib/public-acquisition.cjs");
const { verifyPinnedVerifier } = require("./release-gate.cjs");

const desktop = path.resolve(__dirname, "..");

function releaseArtifactPaths(root, version, platform = process.platform, arch = process.arch) {
  if (platform === "win32" && arch === "x64") return {
    target: "windows:x64",
    artifact: path.join(root, "dist", `OC-${version}-win-x64.exe`),
    executable: path.join(root, "dist", "win-unpacked", "OC.exe"),
  };
  if (platform === "darwin" && ["x64", "arm64"].includes(arch)) return {
    target: `macos:${arch}`,
    artifact: path.join(root, "dist", `OC-${version}-mac-${arch}.zip`),
    executable: path.join(root, "dist", arch === "arm64" ? "mac-arm64" : "mac", "OC.app"),
  };
  throw new Error(`Production desktop artifact verification is unsupported on ${platform}:${arch}.`);
}

function digest(file) {
  const hash = createHash("sha256");
  const handle = fs.openSync(file, "r");
  const buffer = Buffer.allocUnsafe(1024 * 1024);
  try {
    let count;
    do {
      count = fs.readSync(handle, buffer, 0, buffer.length, null);
      if (count) hash.update(buffer.subarray(0, count));
    } while (count);
  } finally { fs.closeSync(handle); }
  return hash.digest("hex");
}

async function verifyReleaseArtifact() {
  assert.equal(process.env.CI, "true", "Production artifact verification runs only in CI.");
  assert.equal(process.env.OC_DESKTOP_RELEASE, "1", "Production artifact verification requires OC_DESKTOP_RELEASE=1.");
  assert.equal(process.env.OC_DESKTOP_LIFECYCLE_CI, "ephemeral-only", "Use only an explicitly disposable native runner.");
  const version = require(path.join(desktop, "package.json")).version;
  const paths = releaseArtifactPaths(desktop, version);
  assert.equal(paths.target, nativeTarget(), "Production artifact target differs from the native runner.");
  for (const [kind, value] of Object.entries({ artifact: paths.artifact, executable: paths.executable })) {
    const details = fs.lstatSync(value);
    assert(kind === "executable" && process.platform === "darwin" ? details.isDirectory() : details.isFile(),
      `Production ${kind} is missing or has the wrong type: ${value}`);
    assert(!details.isSymbolicLink(), `Production ${kind} cannot be a symlink.`);
  }
  const security = process.platform === "win32"
    ? require("../lifecycle-tests/public-windows.cjs").inspectSecurity(paths.artifact, paths.executable, true)
    : require("../lifecycle-tests/public-macos.cjs").inspectSecurity(paths.artifact, paths.executable, true);
  const runtimeDirectory = process.platform === "win32"
    ? path.join(path.dirname(paths.executable), "resources", "runtime", "oc-runtime")
    : path.join(paths.executable, "Contents", "Resources", "runtime", "oc-runtime");
  verifyPinnedVerifier(runtimeDirectory, process.platform);
  const runtimeMetadata = JSON.parse(fs.readFileSync(path.join(runtimeDirectory, "personal-release.json"), "utf8"));
  const details = fs.statSync(paths.artifact);
  const receipt = {
    schema: "oc.desktop-release-artifact/1",
    verified_at: new Date().toISOString(),
    version,
    target: paths.target,
    filename: path.basename(paths.artifact),
    size: details.size,
    sha256: digest(paths.artifact),
    runtime_verifier_sha256: runtimeMetadata.cosignSha256,
    security,
  };
  const outputDirectory = path.join(desktop, "test-results", "release-candidate");
  fs.mkdirSync(outputDirectory, { recursive: true });
  const output = path.join(outputDirectory, `${paths.target.replace(":", "-")}.json`);
  fs.writeFileSync(output, `${JSON.stringify(receipt, null, 2)}\n`, { flag: "wx" });
  console.log(`PASS: verified signed production artifact ${receipt.filename}.`);
  return receipt;
}

if (require.main === module) {
  verifyReleaseArtifact().catch((error) => {
    console.error(`FAIL: verify desktop release artifact: ${error.message}`);
    process.exitCode = 1;
  });
}

module.exports = { releaseArtifactPaths, verifyReleaseArtifact };
