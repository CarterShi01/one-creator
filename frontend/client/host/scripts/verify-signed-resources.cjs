"use strict";

const fs = require("node:fs");
const path = require("node:path");
const { verifyHostingComponent, verifyReleaseMetadata } = require("./release-gate.cjs");

module.exports = async function verifySignedResources(context) {
  if (process.env.OC_DESKTOP_RELEASE !== "1") return;
  const platform = context.electronPlatformName;
  const resources = platform === "darwin"
    ? path.join(context.appOutDir, "OC.app", "Contents", "Resources")
    : path.join(context.appOutDir, "resources");
  const manifest = verifyReleaseMetadata(path.join(resources, "runtime"));
  const hosting = path.join(resources, "hosting");
  if (fs.existsSync(hosting)) verifyHostingComponent(hosting, manifest, platform);
};
