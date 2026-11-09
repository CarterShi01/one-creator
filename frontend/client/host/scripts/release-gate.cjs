"use strict";

const fs = require("node:fs");
const path = require("node:path");

const APPROVED_OFFICIAL_HOMES = new Set(["https://oc.enjoyapier.cloud"]);

// The bundled runtime describes itself in runtime/runtime.json
// (deployment/native/build_bundle.py). A production package must carry a
// complete, versioned runtime bound to the approved official account origin.
function verifyReleaseMetadata(directory) {
  const manifestPath = path.join(directory, "runtime.json");
  if (!fs.existsSync(manifestPath) || !fs.lstatSync(manifestPath).isFile()
      || fs.lstatSync(manifestPath).isSymbolicLink()) {
    throw new Error("Production desktop release requires the bundled runtime manifest.");
  }
  const manifest = JSON.parse(fs.readFileSync(manifestPath, "utf8"));
  if (manifest.schema !== "contextoctopus.native-bundle/1") {
    throw new Error("The bundled runtime manifest has an unknown schema.");
  }
  if (!/^[0-9]+\.[0-9]+\.[0-9]+(?:-[0-9A-Za-z.-]+)?-[0-9a-f]{12}$/.test(manifest.release_id ?? "")) {
    throw new Error("The bundled runtime must carry an exact release identity.");
  }
  if (!APPROVED_OFFICIAL_HOMES.has(manifest.official_home)) {
    throw new Error("Production runtime requires the approved HTTPS account-service origin.");
  }
  for (const part of ["python", "product", "facade", path.join("envs", "core"), path.join("envs", "omnigent")]) {
    if (!fs.existsSync(path.join(directory, part))) throw new Error(`The bundled runtime is incomplete: ${part}`);
  }
  if (manifest.web !== true) throw new Error("Production runtime requires the Web Workspace build.");
  return manifest;
}

module.exports = async function releaseGate() {
  if (process.env.OC_DESKTOP_RELEASE !== "1") return;
  for (const name of ["CSC_LINK", "CSC_KEY_PASSWORD"]) {
    if (!process.env[name]) throw new Error(`Production desktop release requires ${name}.`);
  }
  if (process.platform === "darwin") {
    for (const name of ["APPLE_ID", "APPLE_APP_SPECIFIC_PASSWORD", "APPLE_TEAM_ID"]) {
      if (!process.env[name]) throw new Error(`Production macOS release requires ${name}.`);
    }
  }
  verifyReleaseMetadata(path.resolve(__dirname, "..", "build", "runtime"));
};
module.exports.verifyReleaseMetadata = verifyReleaseMetadata;
