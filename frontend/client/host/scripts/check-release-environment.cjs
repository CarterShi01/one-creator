"use strict";

const assert = require("node:assert/strict");
const packageVersion = require("../package.json").version;
const { releaseAuthority } = require("./release-authority.cjs");
const { windowsSigningAuthority } = require("./windows-signing.cjs");

function checkReleaseEnvironment(env = process.env, platform = process.platform, arch = process.arch) {
  const authority = releaseAuthority(env, { requireEphemeral: true });
  assert.equal(env.OC_CANDIDATE_VERSION, packageVersion,
    `Candidate ${env.OC_CANDIDATE_VERSION || "(missing)"} differs from desktop source ${packageVersion}.`);
  assert(platform === "win32" && arch === "x64" || platform === "darwin" && ["x64", "arm64"].includes(arch),
    `Unsupported signed desktop runner ${platform}:${arch}.`);
  let signing;
  if (platform === "win32") {
    signing = windowsSigningAuthority(env).kind;
  } else {
    for (const name of ["CSC_LINK", "CSC_KEY_PASSWORD"]) assert(env[name], `Signed macOS candidate requires ${name}.`);
    for (const name of ["APPLE_ID", "APPLE_APP_SPECIFIC_PASSWORD", "APPLE_TEAM_ID"]) {
      assert(env[name], `Signed macOS candidate requires ${name}.`);
    }
    signing = "apple-developer-id";
  }
  return { version: packageVersion, platform, arch, authority: authority.kind, signing };
}

if (require.main === module) {
  try {
    const result = checkReleaseEnvironment();
    console.log(`Release environment accepted for ${result.platform}:${result.arch} v${result.version} by ${result.authority} (${result.signing}).`);
  } catch (error) {
    console.error(`FAIL: signed desktop release environment: ${error.message}`);
    process.exitCode = 1;
  }
}

module.exports = { checkReleaseEnvironment };
