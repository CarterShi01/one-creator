"use strict";

// Stage the hosting component into build/hosting so the installer carries it.
//
//   node scripts/stage-hosting.cjs <unpacked hosting bundle> [--platform win32|darwin|linux]
//
// The input is the unpacked, verified bundle that deployment/official/
// autopilot_bundle.py builds for the same platform (its `bin/oc-autopilot`
// launcher on Linux and macOS; `python/python.exe` on Windows). This script
// copies it and writes the one manifest the application reads; it does not
// build, download or verify the bundle's contents.

const fs = require("node:fs");
const path = require("node:path");
const { MANIFEST_SCHEMA } = require("../lib/hosting.cjs");

function manifestFor(platform, root, exists = fs.existsSync) {
  if (platform === "win32") {
    const file = path.join("python", "python.exe");
    if (!exists(path.join(root, file))) throw new Error("hosting bundle has no python/python.exe");
    // A relocatable Windows interpreter does not read a launcher script: the
    // module path is given through the environment, relative to the bundle.
    return {
      schema: MANIFEST_SCHEMA, file, args: ["-s", "-m", "oc_autopilot"],
      env: { PYTHONPATH: ["{root}\\product", "{root}\\envs\\core"].join(";"), PYTHONNOUSERSITE: "1", PYTHONDONTWRITEBYTECODE: "1" },
    };
  }
  const file = path.join("bin", "oc-autopilot");
  if (!exists(path.join(root, file))) throw new Error("hosting bundle has no bin/oc-autopilot");
  return { schema: MANIFEST_SCHEMA, file, args: [], env: {} };
}

function stage(source, destination, platform = process.platform) {
  const root = path.resolve(source);
  if (!fs.statSync(root).isDirectory()) throw new Error("the hosting bundle must be an unpacked directory");
  const manifest = manifestFor(platform, root);
  fs.rmSync(destination, { recursive: true, force: true });
  fs.mkdirSync(path.dirname(destination), { recursive: true });
  // Launchers and the interpreter keep their modes and relative links.
  fs.cpSync(root, destination, { recursive: true, verbatimSymlinks: true });
  fs.writeFileSync(path.join(destination, "hosting.json"), `${JSON.stringify(manifest, null, 2)}\n`);
  return manifest;
}

if (require.main === module) {
  const args = process.argv.slice(2);
  const at = args.indexOf("--platform");
  const platform = at >= 0 ? args.splice(at, 2)[1] : process.platform;
  if (args.length !== 1 || !["win32", "darwin", "linux"].includes(platform)) {
    console.error("usage: node scripts/stage-hosting.cjs <unpacked hosting bundle> [--platform win32|darwin|linux]");
    process.exit(2);
  }
  const destination = path.join(__dirname, "..", "build", "hosting");
  const manifest = stage(args[0], destination, platform);
  console.log(`staged hosting component for ${platform}: ${manifest.file}`);
}

module.exports = { manifestFor, stage };
