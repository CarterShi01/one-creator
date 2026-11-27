"use strict";

// Stage the hosting component into build/hosting so the installer carries it.
//
//   node scripts/stage-hosting.cjs <unpacked hosting bundle> [--platform win32|darwin|linux]
//
// The input is the unpacked, verified component that deployment/official/
// hosting_bundle.py builds for the same platform (its `bin/oc-hosting`
// launcher on Linux and macOS; `python/python.exe` on Windows). This script
// copies it, places the pinned ACP adapters and the Agent directory, and writes
// the one manifest the application reads; it does not build, download or verify
// the bundle's native contents (the release gate does).
//
// Adapters: the bundle normally carries `adapters/` already. When
// OC_HOSTING_ADAPTERS names a pre-fetched, pinned adapter folder (one
// sub-folder per adapter with an adapter.json), that folder replaces them.
// Nothing is fetched from the network here.

const fs = require("node:fs");
const path = require("node:path");
const { MANIFEST_SCHEMA } = require("../lib/hosting.cjs");

const ADAPTER_SCHEMA = "oc.hosting-adapter/1";

function manifestFor(platform, root, exists = fs.existsSync) {
  const common = { OC_HOSTING_ROOT: "{root}", OC_HOSTING_CATALOG: platform === "win32" ? "{root}\\catalog.json" : "{root}/catalog.json" };
  if (platform === "win32") {
    const file = path.join("python", "python.exe");
    if (!exists(path.join(root, file))) throw new Error("hosting bundle has no python/python.exe");
    // A relocatable Windows interpreter does not read a launcher script: the
    // module path is given through the environment, relative to the bundle.
    return {
      schema: MANIFEST_SCHEMA, file, args: ["-s", "-m", "oc_hosting"],
      env: { ...common, PYTHONPATH: "{root}\\product", PYTHONNOUSERSITE: "1",
        PYTHONSAFEPATH: "1", PYTHONDONTWRITEBYTECODE: "1" },
    };
  }
  const file = path.join("bin", "oc-hosting");
  if (!exists(path.join(root, file))) throw new Error("hosting bundle has no bin/oc-hosting");
  return { schema: MANIFEST_SCHEMA, file, args: [], env: common };
}

/** The adapters the Agent directory launches (rows with launch.kind adapter). */
function requiredAdapters(catalog) {
  const rows = Array.isArray(catalog?.agents) ? catalog.agents : [];
  return [...new Set(rows.filter((row) => row?.hosting?.launch?.kind === "adapter").map((row) => String(row.hosting.launch.adapter)))];
}

/** Every adapter the directory needs is present with a safe entry inside its folder. */
function checkAdapters(root, catalog) {
  for (const name of requiredAdapters(catalog)) {
    const folder = path.join(root, "adapters", name);
    let manifest;
    try { manifest = JSON.parse(fs.readFileSync(path.join(folder, "adapter.json"), "utf8")); }
    catch { throw new Error(`hosting component has no adapter ${name}`); }
    const entry = String(manifest?.entry ?? "");
    if (manifest?.schema !== ADAPTER_SCHEMA || manifest.name !== name || !entry || path.isAbsolute(entry)
        || entry.split(/[\\/]/).includes("..") || !fs.existsSync(path.join(folder, entry))) {
      throw new Error(`hosting adapter ${name} is invalid`);
    }
  }
}

function stage(source, destination, platform = process.platform, { adapters = process.env.OC_HOSTING_ADAPTERS } = {}) {
  const root = path.resolve(source);
  if (!fs.statSync(root).isDirectory()) throw new Error("the hosting bundle must be an unpacked directory");
  const manifest = manifestFor(platform, root);
  const catalogSource = path.join(root, "product", "oc_hosting", "catalog.json");
  if (!fs.existsSync(catalogSource)) throw new Error("hosting bundle has no Agent directory (product/oc_hosting/catalog.json)");
  fs.rmSync(destination, { recursive: true, force: true });
  fs.mkdirSync(path.dirname(destination), { recursive: true });
  // Launchers and the interpreter keep their modes and relative links.
  fs.cpSync(root, destination, { recursive: true, verbatimSymlinks: true });
  if (adapters) {
    fs.rmSync(path.join(destination, "adapters"), { recursive: true, force: true });
    fs.cpSync(path.resolve(adapters), path.join(destination, "adapters"), { recursive: true, verbatimSymlinks: false });
  }
  fs.copyFileSync(catalogSource, path.join(destination, "catalog.json"));
  checkAdapters(destination, JSON.parse(fs.readFileSync(catalogSource, "utf8")));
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

module.exports = { checkAdapters, manifestFor, requiredAdapters, stage };
