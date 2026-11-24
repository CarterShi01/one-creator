"use strict";

const base = require("./package.json").build;
const production = process.env.OC_DESKTOP_RELEASE === "1";
const { windowsSigntoolOptions } = require("./scripts/windows-signing.cjs");
const windowsSigning = production
  ? windowsSigntoolOptions(process.env, { required: process.platform === "win32" })
  : null;

// The hosting component ("托管") is part of every desktop build for a
// supported target (scripts/stage-hosting.cjs); the release gate refuses a
// production build without it. A development build without it reports
// hosting as unavailable.
const hostingStaged = require("node:fs").existsSync(require("node:path").join(__dirname, "build", "hosting", "hosting.json"));

module.exports = {
  ...base,
  extraResources: [
    ...base.extraResources,
    ...(hostingStaged ? [{ from: "build/hosting", to: "hosting" }] : []),
  ],
  forceCodeSigning: production,
  win: {
    ...base.win,
    ...(windowsSigning ? { signtoolOptions: windowsSigning.options } : {}),
  },
  mac: {
    ...base.mac,
    notarize: production,
  },
};
