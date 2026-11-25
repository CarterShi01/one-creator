"use strict";

const crypto = require("node:crypto");
const fs = require("node:fs");
const path = require("node:path");
const { windowsSigningAuthority } = require("./windows-signing.cjs");

const APPROVED_OFFICIAL_HOMES = new Set(["https://oc.enjoyapier.cloud"]);
const HOSTING_SCHEMA = "oc.client-hosting/1";
const HOSTING_RUNTIME_SCHEMA = "oc.hosting-native-bundle/1";
const ADAPTER_SCHEMA = "oc.hosting-adapter/1";
/** Desktop targets that must carry hosting: electron platform-arch → component platform. */
const HOSTING_TARGETS = Object.freeze({
  "win32-x64": "windows-x86_64", "darwin-arm64": "macos-arm64", "linux-x64": "linux-x86_64", "linux-arm64": "linux-arm64",
});
// electron-builder passes its Arch enum as a number.
const BUILDER_ARCH = ["ia32", "x64", "armv7l", "arm64", "universal"];

/** The component platform a desktop build must carry, or null when that target has none. */
function hostingTarget(platform, arch) {
  const name = typeof arch === "number" ? BUILDER_ARCH[arch] : String(arch ?? "");
  return HOSTING_TARGETS[`${platform}-${name}`] ?? null;
}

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

function regularJson(filename, label) {
  if (!fs.existsSync(filename) || !fs.lstatSync(filename).isFile()
      || fs.lstatSync(filename).isSymbolicLink()) {
    throw new Error(`${label} is missing or is not a regular file.`);
  }
  try { return JSON.parse(fs.readFileSync(filename, "utf8")); }
  catch { throw new Error(`${label} is invalid.`); }
}

function safeChild(directory, relative, label) {
  if (typeof relative !== "string" || !relative || path.isAbsolute(relative)
      || relative.split(/[\\/]/).includes("..")) throw new Error(`${label} names an unsafe path.`);
  const root = fs.realpathSync(directory);
  const target = path.resolve(directory, relative);
  if (!fs.existsSync(target) || !fs.lstatSync(target).isFile() || fs.lstatSync(target).isSymbolicLink()) {
    throw new Error(`${label} is missing or is not a regular file.`);
  }
  const actual = fs.realpathSync(target);
  if (actual !== root && !actual.startsWith(`${root}${path.sep}`)) throw new Error(`${label} escapes its bundle.`);
  return target;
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

/**
 * The hosting component is part of every desktop build. Bind it to the same
 * source revision and platform, re-run its no-source and native-library
 * digest gates, and check that it carries the Agent directory and every ACP
 * adapter that directory launches.
 */
function verifyHostingComponent(directory, releaseManifest, platform = process.platform, target = null) {
  const launch = regularJson(path.join(directory, "hosting.json"), "Hosting launch manifest");
  if (!launch || launch.schema !== HOSTING_SCHEMA || !Array.isArray(launch.args)
      || !launch.env || typeof launch.env !== "object" || Array.isArray(launch.env)) {
    throw new Error("Hosting launch manifest has an unknown schema or shape.");
  }
  safeChild(directory, launch.file, "Hosting executable");

  const manifest = regularJson(path.join(directory, "runtime.json"), "Hosting runtime manifest");
  const revision = String(releaseManifest?.release_id ?? "").match(/-([0-9a-f]{12})$/)?.[1];
  const expectedPlatform = target ? new RegExp(`^${target}$`) : platform === "win32" ? /^windows-x86_64$/
    : platform === "darwin" ? /^macos-arm64$/ : /^linux-(?:arm64|x86_64)$/;
  if (!manifest || manifest.schema !== HOSTING_RUNTIME_SCHEMA
      || !/^[0-9a-f]{40}$/.test(manifest.source_revision ?? "")
      || !revision || !manifest.source_revision.startsWith(revision)
      || !expectedPlatform.test(manifest.platform ?? "")) {
    throw new Error("Hosting runtime is not bound to this release source and platform.");
  }
  for (const part of ["python", "product", "adapters"]) {
    if (!fs.existsSync(path.join(directory, part))) throw new Error(`Hosting runtime is incomplete: ${part}`);
  }
  const catalog = regularJson(path.join(directory, "catalog.json"), "Hosting Agent directory");
  if (catalog?.schema !== "oc.agent-catalog/1" || !Array.isArray(catalog.agents)) {
    throw new Error("Hosting Agent directory has an unknown schema.");
  }
  const needed = [...new Set(catalog.agents.filter((row) => row?.hosting?.launch?.kind === "adapter")
    .map((row) => String(row.hosting.launch.adapter)))];
  for (const name of needed) {
    const adapter = regularJson(path.join(directory, "adapters", name, "adapter.json"), `Hosting adapter ${name}`);
    if (adapter?.schema !== ADAPTER_SCHEMA || adapter.name !== name || !adapter.version
        || manifest.adapters?.[name] !== adapter.version) {
      throw new Error(`Hosting adapter ${name} is not the pinned one this component was built with.`);
    }
    safeChild(path.join(directory, "adapters", name), adapter.entry, `Hosting adapter ${name} entry`);
  }

  const receipt = regularJson(path.join(directory, "product", "product-protection.json"),
    "Hosting protection receipt");
  const library = receipt?.library;
  if (receipt?.schema !== "contextoctopus.product-protection/1" || !library
      || !["_oc_native.so", "_oc_native.pyd"].includes(library.file)
      || !/^[0-9a-f]{64}$/.test(library.sha256 ?? "")) {
    throw new Error("Hosting product is not protected by the approved native receipt.");
  }
  const libraryPath = safeChild(path.join(directory, "product"), library.file, "Hosting native library");
  const digest = crypto.createHash("sha256").update(fs.readFileSync(libraryPath)).digest("hex");
  if (digest !== library.sha256 || manifest.protection?.library?.sha256 !== digest
      || manifest.protection?.library?.file !== library.file) {
    throw new Error("Hosting native library does not match its protection receipt.");
  }
  const sources = sourceFiles(path.join(directory, "product"));
  if (sources.length) {
    throw new Error(`Python or native source was packaged with hosting: ${path.relative(directory, sources[0])}`);
  }
  const proprietary = Object.entries(receipt.modules ?? {})
    .filter(([name]) => name.startsWith("oc_hosting/"));
  if (!proprietary.length || proprietary.some(([, value]) => value?.tier !== "native")) {
    throw new Error("The proprietary hosting layer is not entirely native.");
  }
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
  const root = path.resolve(__dirname, "..", "build");
  const manifest = verifyReleaseMetadata(path.join(root, "runtime"));
  // Hosting ships inside every desktop build for a supported target; a missing
  // component fails the release instead of shipping a client that cannot host.
  const hosting = path.join(root, "hosting");
  const target = hostingTarget(platform, context.arch ?? process.arch);
  if (target) {
    if (!fs.existsSync(path.join(hosting, "hosting.json"))) {
      throw new Error(`Production desktop release for ${target} requires the hosting component (build/hosting).`);
    }
    verifyHostingComponent(hosting, manifest, platform, target);
  } else if (fs.existsSync(hosting)) {
    verifyHostingComponent(hosting, manifest, platform);
  }
};
module.exports.hostingTarget = hostingTarget;
module.exports.HOSTING_TARGETS = HOSTING_TARGETS;
module.exports.verifyReleaseMetadata = verifyReleaseMetadata;
module.exports.verifyProtectedProduct = verifyProtectedProduct;
module.exports.verifyHostingComponent = verifyHostingComponent;
