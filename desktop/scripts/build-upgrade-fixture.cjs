"use strict";

const path = require("node:path");
const { spawnSync } = require("node:child_process");
if (process.env.CI !== "true" || process.env.OC_DESKTOP_LIFECYCLE_CI !== "ephemeral-only") {
  throw new Error("Upgrade fixtures are built only in the explicitly isolated native CI lifecycle job.");
}
const root = path.resolve(__dirname, "..");
const [major, minor, patch] = require("../package.json").version.split(".").map(Number);
if (![major, minor, patch].every(Number.isInteger)) throw new Error("Expected a stable three-part fixture base version.");
const version = `${major}.${minor}.${patch + 1}`;
const result = spawnSync(process.execPath, [
  path.join(root, "node_modules", "electron-builder", "cli.js"),
  "--config", "electron-builder.config.cjs", "--publish", "never",
  `--config.extraMetadata.version=${version}`,
  "--config.artifactName=OC-upgrade-${version}-${os}-${arch}.${ext}",
], { cwd: root, env: process.env, stdio: "inherit", shell: false });
if (result.error) throw result.error;
process.exitCode = result.status ?? 1;
