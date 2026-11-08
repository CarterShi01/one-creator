"use strict";

// Build the bundled OC interface and copy it next to main.cjs as app/.
// The installer ships these files; the window loads them from oc-app://workspace.

const { spawnSync } = require("node:child_process");
const fs = require("node:fs");
const path = require("node:path");

const desktop = path.resolve(__dirname, "..");
const source = path.resolve(desktop, "..", "frontend", "client");
const target = path.join(desktop, "app");
const npm = process.platform === "win32" ? "npm.cmd" : "npm";

if (process.env.OC_DESKTOP_SKIP_APP_BUILD !== "1") {
  const built = spawnSync(npm, ["run", "build"], { cwd: source, stdio: "inherit", shell: process.platform === "win32" });
  if (built.status !== 0) process.exit(built.status ?? 1);
}
const dist = path.join(source, "dist");
if (!fs.existsSync(path.join(dist, "index.html"))) {
  console.error(`OC interface build is missing: ${dist}`);
  process.exit(1);
}
fs.rmSync(target, { recursive: true, force: true });
fs.cpSync(dist, target, {
  recursive: true,
  // Source maps stay out of the installer; the build keeps them for diagnostics.
  filter: (file) => !file.endsWith(".map"),
});
process.stdout.write(`✓ bundled OC interface copied to ${path.relative(desktop, target)}\n`);
