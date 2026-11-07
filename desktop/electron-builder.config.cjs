"use strict";

const base = require("./package.json").build;
const production = process.env.OC_DESKTOP_RELEASE === "1";

module.exports = {
  ...base,
  forceCodeSigning: production,
  afterPack: production ? "./scripts/seal-release-verifier.cjs" : undefined,
  mac: {
    ...base.mac,
    notarize: production,
    signIgnore: production ? ["/Resources/runtime/oc-runtime/tools/cosign$"] : undefined,
  },
};
