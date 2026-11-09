"use strict";

const path = require("node:path");
const { verifyReleaseMetadata } = require("./release-gate.cjs");

module.exports = async function verifySignedResources(context) {
  if (process.env.OC_DESKTOP_RELEASE !== "1") return;
  const platform = context.electronPlatformName;
  const resources = platform === "darwin"
    ? path.join(context.appOutDir, "OC.app", "Contents", "Resources")
    : path.join(context.appOutDir, "resources");
  verifyReleaseMetadata(path.join(resources, "runtime", "oc-runtime"));
};
