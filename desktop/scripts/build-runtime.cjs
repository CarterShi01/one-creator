"use strict";

const fs = require("node:fs");
const path = require("node:path");
const { spawnSync } = require("node:child_process");
const root = path.resolve(__dirname, "..");
const local = path.join(root, ".venv", process.platform === "win32" ? "Scripts" : "bin", process.platform === "win32" ? "python.exe" : "python");
const python = process.env.OC_DESKTOP_PYTHON || (fs.existsSync(local) ? local : "python3");
const result = spawnSync(python, [path.join(root, "build_runtime.py")], {
  stdio: "inherit", shell: false, windowsHide: true,
});
if (result.error) throw result.error;
process.exitCode = result.status ?? 1;
