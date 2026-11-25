"use strict";

// Assemble resources/runtime with deployment/native/build_bundle.py: a
// relocatable CPython, the hash-locked dependency environments, the product
// sources, the host-control facade and the web builds. Nothing else is needed
// on a person's computer to run OC.
//
// Inputs (environment):
//   OC_RUNTIME_PLATFORM   windows-x86_64 | linux-x86_64 | linux-arm64 | macos-arm64 | macos-x86_64
//                         (default: this machine)
//   OC_PYTHON_ARCHIVE     optional local python-build-standalone *install_only* archive;
//   OC_PYTHON_SHA256      its SHA-256 (default: the pinned download in deployment/native/locks/python.json)
//   OC_RELEASE_ID         <version>-<12 hex of the source revision> (default: package version + HEAD)
//   OC_WEB_DIST           Web Workspace build (default: frontend/web/dist when present)
//   OC_DESKTOP_PYTHON     Python 3.12 used to run the builder (default: python3)
//   OC_SOURCE_PRODUCT     1 = developer build that ships Python sources (never releasable);
//                         by default the product is compiled into one native library
//   OC_NATIVE_CACHE       build cache, including the compile cache (default: .gen/native-cache)
//   OC_HOSTING_BUNDLE     the unpacked hosting component for the same platform
//                         (deployment/official/hosting_bundle.py); required for a
//                         production build of windows-x86_64, macos-arm64, linux-x86_64, linux-arm64
//   OC_HOSTING_ADAPTERS   optional pre-fetched pinned ACP adapters replacing the bundle's own
const fs = require("node:fs");
const path = require("node:path");
const { spawnSync } = require("node:child_process");

const root = path.resolve(__dirname, "..");
const repository = path.resolve(root, "..", "..", "..");
const version = require(path.join(root, "package.json")).version;

function nativePlatform() {
  const arch = process.arch === "arm64" ? "arm64" : "x86_64";
  if (process.platform === "win32") return "windows-x86_64";
  if (process.platform === "darwin") return `macos-${arch}`;
  return `linux-${arch}`;
}

function revision() {
  const result = spawnSync("git", ["rev-parse", "HEAD"], { cwd: repository, encoding: "utf8", windowsHide: true });
  const value = (result.stdout || "").trim();
  return /^[0-9a-f]{40}$/.test(value) ? value.slice(0, 12) : "0".repeat(12);
}

const web = process.env.OC_WEB_DIST || path.join(repository, "frontend", "web", "dist");
const targetPlatform = process.env.OC_RUNTIME_PLATFORM || nativePlatform();
const args = [
  path.join(repository, "deployment", "native", "build_bundle.py"),
  "--output", path.join(root, "build", "runtime"), "--replace",
  "--platform", targetPlatform,
  "--release-id", process.env.OC_RELEASE_ID || `${version}-${revision()}`,
  "--official-home", require(path.join(root, "package.json")).ocOfficialHome,
];
if (process.env.OC_PYTHON_ARCHIVE) args.push("--python-archive", process.env.OC_PYTHON_ARCHIVE, "--python-sha256", process.env.OC_PYTHON_SHA256 || "");
if (fs.existsSync(path.join(web, "index.html"))) args.push("--web-dist", web);
if (process.env.OC_SOURCE_PRODUCT === "1") args.push("--source-product");
if (process.env.OC_NATIVE_CACHE) args.push("--cache", process.env.OC_NATIVE_CACHE);
const result = spawnSync(process.env.OC_DESKTOP_PYTHON || "python3", args, {
  cwd: repository, stdio: "inherit", shell: false, windowsHide: true,
});
if (result.error) throw result.error;
if (result.status !== 0) {
  process.exitCode = result.status ?? 1;
} else {
  // Never let a component staged for an earlier target leak into this build.
  // Hosting is part of every desktop build for a supported target: the
  // controlled build supplies the verified, unpacked component for that same
  // platform (OC_HOSTING_BUNDLE) and, optionally, the pinned adapters
  // (OC_HOSTING_ADAPTERS). A production build without it fails here and again
  // in the release gate; a development build without it reports hosting as
  // unavailable.
  const hosting = path.join(root, "build", "hosting");
  fs.rmSync(hosting, { recursive: true, force: true });
  const desktopPlatform = targetPlatform.startsWith("windows-") ? "win32"
    : targetPlatform.startsWith("macos-") ? "darwin" : "linux";
  const { HOSTING_TARGETS, verifyHostingComponent } = require("./release-gate.cjs");
  const supported = Object.values(HOSTING_TARGETS).includes(targetPlatform);
  if (process.env.OC_HOSTING_BUNDLE) {
    require("./stage-hosting.cjs").stage(process.env.OC_HOSTING_BUNDLE, hosting, desktopPlatform);
    const releaseManifest = JSON.parse(fs.readFileSync(path.join(root, "build", "runtime", "runtime.json"), "utf8"));
    verifyHostingComponent(hosting, releaseManifest, desktopPlatform, supported ? targetPlatform : null);
  } else if (supported && process.env.OC_DESKTOP_RELEASE === "1") {
    console.error(`A production desktop build for ${targetPlatform} must carry hosting: set OC_HOSTING_BUNDLE.`);
    process.exitCode = 1;
  }
}
