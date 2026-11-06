"use strict";

const fs = require("node:fs");
const path = require("node:path");
const { spawnSync } = require("node:child_process");
const root = path.resolve(__dirname, "..");
const executable = process.platform === "win32"
  ? path.join(root, "dist", "win-unpacked", "OC.exe")
  : path.join(root, "dist", process.arch === "arm64" ? "mac-arm64" : "mac", "OC.app", "Contents", "MacOS", "OC");
if (!fs.existsSync(executable)) throw new Error("Build the native application before its packaged journey test.");
const env = { ...process.env, OC_DESKTOP_PACKAGED: "1", OC_DESKTOP_PACKAGED_EXECUTABLE: executable };
delete env.ELECTRON_RUN_AS_NODE;
const result = spawnSync(process.execPath, [
  require.resolve("@playwright/test/cli"), "test", "ui-tests/packaged.spec.cjs",
], { cwd: root, env, stdio: "inherit", shell: false });
if (result.error) throw result.error;
process.exitCode = result.status ?? 1;
