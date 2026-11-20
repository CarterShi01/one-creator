"use strict";

const base = require("./package.json").build;
const production = process.env.OC_DESKTOP_RELEASE === "1";
const { windowsSigntoolOptions } = require("./scripts/windows-signing.cjs");
const windowsSigning = production
  ? windowsSigntoolOptions(process.env, { required: process.platform === "win32" })
  : null;

// The hosting component ("本机托管") is part of the application when the
// release build staged one for this platform (scripts/stage-hosting.cjs). A
// build without it still works; hosting then reports itself unavailable.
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
