"use strict";

const path = require("node:path");
const { spawnSync } = require("node:child_process");
if (process.env.CI !== "true" || process.env.OC_DESKTOP_LIFECYCLE_CI !== "ephemeral-only") {
  throw new Error("Native installer lifecycle tests must run in explicitly isolated CI.");
}
const root = path.resolve(__dirname, "..");
const [major, minor, patch] = require("../package.json").version.split(".").map(Number);
const original = `${major}.${minor}.${patch}`;
const upgrade = `${major}.${minor}.${patch + 1}`;
const platform = process.platform === "win32" ? "win" : "mac";
const extension = process.platform === "win32" ? "exe" : "dmg";
const runner = process.platform === "win32" ? "windows.cjs" : "macos.cjs";
const result = spawnSync(process.execPath, [
  path.join(root, "lifecycle-tests", runner),
  path.join(root, "dist", `OC-${original}-${platform}-${process.arch}.${extension}`),
  path.join(root, "dist", `OC-upgrade-${upgrade}-${platform}-${process.arch}.${extension}`),
], { cwd: root, env: process.env, stdio: "inherit", shell: false });
if (result.error) throw result.error;
process.exitCode = result.status ?? 1;
