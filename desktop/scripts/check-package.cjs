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
const runtime = path.join(root, "build", "runtime", "oc-runtime", process.platform === "win32" ? "oc-runtime.exe" : "oc-runtime");
if (!fs.existsSync(runtime)) throw new Error("Bundled runtime is missing; build it before checking the package.");
const stateRoot = fs.realpathSync.native(fs.mkdtempSync(path.join(require("node:os").tmpdir(), "oc-package-check-")));
try {
  const closure = spawnSync(runtime, ["--check-bundle"], { encoding: "utf8", timeout: 30000, windowsHide: true });
  if (closure.error || closure.status !== 0) {
    // This command is state-free and contains no credentials or user input.
    const detail = [
      closure.error?.code || "",
      `exit=${closure.status}, signal=${closure.signal}`,
      (closure.stdout || "").slice(0, 4000),
      (closure.stderr || "").slice(0, 4000),
    ].filter(Boolean).join("\n");
    throw new Error(`Frozen native dependency/resource validation failed:\n${detail}`);
  }
  const checked = JSON.parse(closure.stdout);
  if (checked.ok !== true || checked.result.frozen !== true || checked.result.bridgeResourcesChecked !== true) {
    throw new Error("Frozen dependency check did not validate the actual packaged resources.");
  }
  const result = spawnSync(runtime, [], {
    input: JSON.stringify({ action: "status", input: {}, stateRoot }),
    encoding: "utf8", timeout: 30000, windowsHide: true,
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
  const executable = process.platform === "win32"
    ? path.join(root, "dist", "win-unpacked", "OC.exe")
    : path.join(root, "dist", process.arch === "arm64" ? "mac-arm64" : "mac", "OC.app", "Contents", "MacOS", "OC");
  if (!fs.existsSync(executable)) throw new Error("Native desktop executable was not packaged.");
  const packagedRuntime = process.platform === "win32"
    ? path.join(root, "dist", "win-unpacked", "resources", "runtime", "oc-runtime")
    : path.resolve(path.dirname(executable), "..", "Resources", "runtime", "oc-runtime");
  for (const resource of [
    ["distribution", "cli", "oc-product.pyz"],
    ["distribution", "cli", "oc.ps1"],
    ["hands", "adapters", "agents.json"],
    ["deployment", "personal-runtime.json"],
  ]) {
    if (!fs.existsSync(path.join(packagedRuntime, "_internal", ...resource))) {
      throw new Error(`Required product resource was not packaged: ${resource.join("/")}`);
    }
    if (!fs.existsSync(path.join(packagedRuntime, "third-party-notices", "Python-LICENSE.txt"))) {
      throw new Error("Packaged Python license notice is missing.");
    }
    const env = { ...process.env };
    delete env.ELECTRON_RUN_AS_NODE;
    const icon = spawnSync(require("electron"), [
      __filename,
      path.join(path.resolve(packagedRuntime, "..", ".."), "app.asar", "assets", "oc.png"),
      path.join(stateRoot, "icon-profile"),
    ], { env, encoding: "utf8", windowsHide: true, timeout: 30000, shell: false });
    if (icon.error || icon.status !== 0) throw new Error("Native packaged icon check failed.");
  }
  console.log(process.env.OC_DESKTOP_RELEASE === "1"
    ? "Bundled production runtime and signed desktop executable verified."
    : "Bundled native runtime and desktop executable verified (unsigned developer build).");
} finally {
  // Only this exact, newly created check directory is owned by this script.
  fs.rmSync(stateRoot, { recursive: true });
}
