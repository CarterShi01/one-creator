"use strict";

const fs = require("node:fs");
const path = require("node:path");
const { createHash } = require("node:crypto");

function verifyPinnedVerifier(directory, platform = process.platform) {
  const manifest = JSON.parse(fs.readFileSync(path.join(directory, "personal-release.json"), "utf8"));
  const verifier = path.join(directory, "tools", platform === "win32" ? "cosign.exe" : "cosign");
  const notice = path.join(directory, "tools", "COSIGN-LICENSE");
  if (!fs.existsSync(notice) || fs.statSync(notice).size === 0) {
    throw new Error("The bundled verifier's upstream license notice is required.");
  }
  if (!fs.existsSync(verifier) || !/^[a-f0-9]{64}$/.test(manifest.cosignSha256 ?? "")) {
    throw new Error("Production desktop release requires its approved native Cosign verifier and SHA-256.");
  }
  const digest = createHash("sha256").update(fs.readFileSync(verifier)).digest("hex");
  if (digest !== manifest.cosignSha256) {
    throw new Error("Bundled verifier bytes changed. Approve and pin the final OS-signed verifier; do not bypass integrity verification.");
  }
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
  if (!fs.existsSync(metadata)) throw new Error("Production desktop release requires approved Personal release metadata.");
  const manifest = JSON.parse(fs.readFileSync(metadata, "utf8"));
  const publicFields = new Set(["releaseUrl", "cosignSha256", "installerImage", "installerVersion", "officialHome"]);
  if (Object.keys(manifest).some((key) => !publicFields.has(key))) {
    throw new Error("Production metadata may contain public release coordinates only, not private paths or credentials.");
  }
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
  verifyPinnedVerifier(path.dirname(metadata));
  if (process.platform === "win32"
      && (!/^ghcr\.io\/cartershi01\/contextoctopus-personal-installer@sha256:[a-f0-9]{64}$/.test(manifest.installerImage ?? "")
        || !/^[0-9]+\.[0-9]+\.[0-9]+(?:-[0-9A-Za-z.-]+)?$/.test(manifest.installerVersion ?? ""))) {
    throw new Error("Production Windows metadata requires the approved digest-pinned installer image and version.");
  }
};
module.exports.verifyPinnedVerifier = verifyPinnedVerifier;
