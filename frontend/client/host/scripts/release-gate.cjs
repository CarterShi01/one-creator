"use strict";

const crypto = require("node:crypto");
const fs = require("node:fs");
const path = require("node:path");
const { windowsSigningAuthority } = require("./windows-signing.cjs");

const APPROVED_OFFICIAL_HOMES = new Set(["https://oc.enjoyapier.cloud"]);

const SOURCE_SUFFIXES = new Set([".py", ".pyx", ".pxd", ".c", ".h", ".o"]);

function sourceFiles(directory) {
  const found = [];
  for (const entry of fs.readdirSync(directory, { withFileTypes: true })) {
    const target = path.join(directory, entry.name);
    if (entry.isDirectory()) found.push(...sourceFiles(target));
    else if (SOURCE_SUFFIXES.has(path.extname(entry.name))) found.push(target);
  }
  return found;
}

// A released product carries no Python source: its modules are compiled into
// one native library (deployment/native/protect.py) that must be the one the
// runtime manifest and the product's protection receipt both name.
function verifyProtectedProduct(directory, manifest) {
  const library = manifest.protection?.library;
  if (!library || !["_oc_native.so", "_oc_native.pyd"].includes(library.file)) {
    throw new Error("Production runtime must be built protected; this one ships Python sources.");
  }
  const receiptPath = path.join(directory, "product", "product-protection.json");
  const libraryPath = path.join(directory, "product", library.file);
  if (!fs.existsSync(receiptPath) || !fs.existsSync(libraryPath)) {
    throw new Error("The protected product is incomplete.");
  }
  const receipt = JSON.parse(fs.readFileSync(receiptPath, "utf8"));
  const digest = crypto.createHash("sha256").update(fs.readFileSync(libraryPath)).digest("hex");
  if (receipt.schema !== "contextoctopus.product-protection/1"
      || receipt.library?.sha256 !== digest || library.sha256 !== digest) {
    throw new Error("The native product library does not match its protection receipt.");
  }
  const sources = [...sourceFiles(path.join(directory, "product")), ...sourceFiles(path.join(directory, "facade"))];
  if (sources.length) {
    throw new Error(`Python source was packaged with a protected product: ${path.relative(directory, sources[0])}`);
  }
}

// The bundled runtime describes itself in runtime/runtime.json
// (deployment/native/build_bundle.py). A production package must carry a
// complete, versioned, protected runtime bound to the approved official
// account origin.
function verifyReleaseMetadata(directory) {
  const manifestPath = path.join(directory, "runtime.json");
  if (!fs.existsSync(manifestPath) || !fs.lstatSync(manifestPath).isFile()
      || fs.lstatSync(manifestPath).isSymbolicLink()) {
    throw new Error("Production desktop release requires the bundled runtime manifest.");
  }
  const manifest = JSON.parse(fs.readFileSync(manifestPath, "utf8"));
  if (manifest.schema !== "contextoctopus.native-bundle/1") {
    throw new Error("The bundled runtime manifest has an unknown schema.");
  }
  if (!/^[0-9]+\.[0-9]+\.[0-9]+(?:-[0-9A-Za-z.-]+)?-[0-9a-f]{12}$/.test(manifest.release_id ?? "")) {
    throw new Error("The bundled runtime must carry an exact release identity.");
  }
  if (!APPROVED_OFFICIAL_HOMES.has(manifest.official_home)) {
    throw new Error("Production runtime requires the approved HTTPS account-service origin.");
  }
  for (const part of ["python", "product", "facade", path.join("envs", "core")]) {
    if (!fs.existsSync(path.join(directory, part))) throw new Error(`The bundled runtime is incomplete: ${part}`);
  }
  if (manifest.web !== true) throw new Error("Production runtime requires the Web Workspace build.");
  verifyProtectedProduct(directory, manifest);
  return manifest;
}

module.exports = async function releaseGate(context = {}) {
  if (process.env.OC_DESKTOP_RELEASE !== "1") return;
  const platform = context.electronPlatformName || process.platform;
  if (platform === "win32") {
    windowsSigningAuthority(process.env);
  } else if (platform === "darwin") {
    for (const name of ["CSC_LINK", "CSC_KEY_PASSWORD"]) {
      if (!process.env[name]) throw new Error(`Production macOS release requires ${name}.`);
    }
    for (const name of ["APPLE_ID", "APPLE_APP_SPECIFIC_PASSWORD", "APPLE_TEAM_ID"]) {
      if (!process.env[name]) throw new Error(`Production macOS release requires ${name}.`);
    }
  } else {
    throw new Error(`Production desktop release is unsupported on ${platform}.`);
  }
  verifyReleaseMetadata(path.resolve(__dirname, "..", "build", "runtime"));
};
module.exports.verifyReleaseMetadata = verifyReleaseMetadata;
module.exports.verifyProtectedProduct = verifyProtectedProduct;
