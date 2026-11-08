"use strict";

// Kept as a compatibility hook for older build invocations. Release trust is
// now the Ed25519 public key embedded in Python code, so there is no external
// verifier binary to download, sign or mutate after packaging.
const path = require("node:path");
const { verifyReleaseMetadata } = require("./release-gate.cjs");

function verifierDirectory(context) {
  return context.electronPlatformName === "darwin"
    ? path.join(context.appOutDir, "OC.app", "Contents", "Resources", "runtime", "oc-runtime")
    : path.join(context.appOutDir, "resources", "runtime", "oc-runtime");
}

async function sealReleaseVerifier(context) {
  if (process.env.OC_DESKTOP_RELEASE !== "1") return;
  verifyReleaseMetadata(verifierDirectory(context));
}

module.exports = sealReleaseVerifier;
module.exports.verifierDirectory = verifierDirectory;
