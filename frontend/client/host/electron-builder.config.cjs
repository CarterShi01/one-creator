"use strict";

const base = require("./package.json").build;
const production = process.env.OC_DESKTOP_RELEASE === "1";
const { windowsSigntoolOptions } = require("./scripts/windows-signing.cjs");
const windowsSigning = production
  ? windowsSigntoolOptions(process.env, { required: process.platform === "win32" })
  : null;

module.exports = {
  ...base,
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
