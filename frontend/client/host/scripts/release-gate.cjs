"use strict";

const fs = require("node:fs");
const path = require("node:path");

function verifyReleaseMetadata(directory) {
  const manifestPath = path.join(directory, "personal-release.json");
  if (!fs.existsSync(manifestPath) || !fs.lstatSync(manifestPath).isFile()
      || fs.lstatSync(manifestPath).isSymbolicLink()) {
    throw new Error("Production desktop release requires owned Personal release metadata.");
  }
  const manifest = JSON.parse(fs.readFileSync(manifestPath, "utf8"));
  const publicFields = new Set(["releaseUrl", "installerImage", "installerVersion", "officialHome"]);
  if (Object.keys(manifest).some((key) => !publicFields.has(key))) {
    throw new Error("Production metadata may contain public release coordinates only.");
  }
  if (!/^oc\.enjoyapier\.cloud\/contextoctopus\/personal\/installer@sha256:[a-f0-9]{64}$/.test(manifest.installerImage ?? "")) {
    throw new Error("Production metadata requires the official digest-pinned installer image.");
  }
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
  const metadata = path.resolve(__dirname, "..", "build", "runtime", "oc-runtime", "personal-release.json");
  const manifest = verifyReleaseMetadata(path.dirname(metadata));
  const release = new URL(manifest.releaseUrl);
  if (release.protocol !== "https:" || release.username || release.password || release.search || release.hash) {
    throw new Error("Personal release metadata must contain a credential-free immutable HTTPS releaseUrl.");
  }
  if (!["releases.contextoctopus.com", "oc.enjoyapier.cloud"].includes(release.hostname)) {
    throw new Error("Personal release metadata must use an approved public release host.");
  }
  if (manifest.installerVersion && release.pathname !==
      `/releases/personal/${manifest.installerVersion}/contextoctopus-personal-${manifest.installerVersion}.tar.gz`) {
    throw new Error("Personal release metadata must use the exact immutable versioned archive path.");
  }
  const home = new URL(manifest.officialHome);
  if (home.protocol !== "https:" || home.username || home.password || home.pathname !== "/" || home.search || home.hash) {
    throw new Error("Production metadata requires the approved HTTPS account-service origin.");
  }
};
module.exports.verifyReleaseMetadata = verifyReleaseMetadata;
