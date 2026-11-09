"use strict";

const fs = require("node:fs");
const path = require("node:path");
const { spawnSync } = require("node:child_process");
// The Electron host lives at frontend/client/host; the Python host-control
// facade it freezes lives at the repository's desktop/ package.
const root = path.resolve(__dirname, "..");
const facade = path.resolve(root, "..", "..", "..", "desktop");
const venv = (base) => path.join(base, ".venv", process.platform === "win32" ? "Scripts" : "bin", process.platform === "win32" ? "python.exe" : "python");
const local = [venv(root), venv(facade)].find((candidate) => fs.existsSync(candidate));
const python = process.env.OC_DESKTOP_PYTHON || local || "python3";
const result = spawnSync(python, [path.join(facade, "build_runtime.py"), "--build-root", path.join(root, "build")], {
  stdio: "inherit", shell: false, windowsHide: true,
});
if (result.error) throw result.error;
process.exitCode = result.status ?? 1;
