"use strict";

const fs = require("node:fs");
const path = require("node:path");
const { spawnSync } = require("node:child_process");
if (process.versions.electron) {
  const { app, nativeImage } = require("electron");
  app.setPath("userData", process.argv[3]);
  app.whenReady().then(() => {
    const icon = nativeImage.createFromPath(process.argv[2]);
    if (icon.isEmpty() || icon.getSize().width !== 1024) throw new Error("Packaged OC icon is unreadable.");
    app.quit();
  }).catch((error) => { console.error(error.message); app.exit(1); });
  return;
}
const root = path.resolve(__dirname, "..");
const { runtimeCommand } = require("../lib/runtime.cjs");
const { verifyReleaseMetadata, verifyProtectedProduct } = require("./release-gate.cjs");

function probe(resources, stateRoot) {
  // The packaged facade must answer a fresh-install status from the bundled
  // interpreter alone (no system Python, no network, no prior state).
  const command = runtimeCommand({ packaged: true, resourcesPath: resources });
  if (!fs.existsSync(command.file)) throw new Error(`Bundled interpreter is missing: ${command.file}`);
  const result = spawnSync(command.file, command.args, {
    cwd: command.cwd, env: command.env,
    input: JSON.stringify({ action: "status", input: {}, stateRoot }),
    encoding: "utf8", timeout: 60000, windowsHide: true,
  });
  if (result.error || result.status !== 0) {
    let detail = result.error?.code || `exit ${result.status}`;
    try {
      const failed = JSON.parse(result.stdout);
      if (failed.ok === false && typeof failed.error?.message === "string") detail += `: ${failed.error.code}: ${failed.error.message}`;
    } catch { detail += ": response was not JSON"; }
    throw new Error(`Bundled runtime failed its isolated status probe (${detail}).`);
  }
  const response = JSON.parse(result.stdout);
  if (response.ok !== true || (response.result.state ?? response.result).phase !== "unconfigured") {
    throw new Error("Bundled runtime returned an invalid fresh-install status.");
  }
  // A status probe intentionally loads little of the product. Import the
  // server surface as well so a Windows package cannot pass while pywin32's
  // relocatable search paths (needed by MCP) are broken.
  const imports = spawnSync(command.file, ["-s", "-c",
    `${process.platform === "win32" ? "import pywintypes; " : ""}from contexture.server import Auth, ContextureOptions, compile_application`], {
    cwd: command.cwd, env: command.env, encoding: "utf8", timeout: 60000, windowsHide: true,
  });
  if (imports.error || imports.status !== 0) {
    throw new Error(`Bundled runtime failed its server import probe (${imports.error?.code || `exit ${imports.status}`}).`);
  }
}

const built = path.join(root, "build", "runtime");
if (!fs.existsSync(path.join(built, "runtime.json"))) throw new Error("Bundled runtime is missing; build it before checking the package.");
const stateRoot = fs.realpathSync.native(fs.mkdtempSync(path.join(require("node:os").tmpdir(), "oc-package-check-")));
try {
  probe(path.join(root, "build"), stateRoot);
  const executable = process.platform === "win32"
    ? path.join(root, "dist", "win-unpacked", "OC.exe")
    : path.join(root, "dist", process.arch === "arm64" ? "mac-arm64" : "mac", "OC.app", "Contents", "MacOS", "OC");
  if (!fs.existsSync(executable)) throw new Error("Native desktop executable was not packaged.");
  const resources = process.platform === "win32"
    ? path.join(root, "dist", "win-unpacked", "resources")
    : path.resolve(path.dirname(executable), "..", "Resources");
  if (process.env.OC_DESKTOP_RELEASE === "1") verifyReleaseMetadata(path.join(resources, "runtime"));
  probe(resources, path.join(stateRoot, "packaged"));
  // A protected product (the default build) has one native library and no
  // Python source; only an explicit developer build still carries sources.
  const packaged = JSON.parse(fs.readFileSync(path.join(resources, "runtime", "runtime.json"), "utf8"));
  if (packaged.protection) verifyProtectedProduct(path.join(resources, "runtime"), packaged);
  for (const resource of packaged.protection ? [
    ["product", packaged.protection.library.file],
    ["product", "oc_app", "__init__.pyc"],
    ["facade", "desktop", "__init__.pyc"],
    ["product", "hands", "adapters", "agents.json"],
  ] : [
    ["product", "oc_app", "hosts", "service", "main.py"],
    ["product", "deployment", "native", "__main__.py"],
    ["product", "contexture", "__init__.py"],
    ["facade", "desktop", "runtime.py"],
    ["product", "hands", "adapters", "agents.json"],
  ]) {
    if (!fs.existsSync(path.join(resources, "runtime", ...resource))) {
      throw new Error(`Required product resource was not packaged: ${resource.join("/")}`);
    }
  }
  const env = { ...process.env };
  delete env.ELECTRON_RUN_AS_NODE;
  const icon = spawnSync(require("electron"), [
    __filename,
    path.join(resources, "app.asar", "assets", "oc.png"),
    path.join(stateRoot, "icon-profile"),
  ], { env, encoding: "utf8", windowsHide: true, timeout: 30000, shell: false });
  if (icon.error || icon.status !== 0) throw new Error("Native packaged icon check failed.");
  console.log(process.env.OC_DESKTOP_RELEASE === "1"
    ? "Bundled production runtime and signed desktop executable verified."
    : "Bundled native runtime and desktop executable verified (unsigned developer build).");
} finally {
  // Only this exact, newly created check directory is owned by this script.
  fs.rmSync(stateRoot, { recursive: true });
}
