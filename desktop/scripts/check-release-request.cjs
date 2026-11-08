"use strict";

const assert = require("node:assert/strict");
const { releaseMetadata } = require("./prepare-release-inputs.cjs");
const { releaseAuthority } = require("./release-authority.cjs");
const sourceVersion = require("../package.json").version;

function canonicalPublicOrigin(value) {
  const parsed = new URL(value);
  assert.equal(parsed.protocol, "https:", "Candidate public origin must use HTTPS.");
  assert.equal(parsed.username, "", "Candidate public origin cannot contain credentials.");
  assert.equal(parsed.password, "", "Candidate public origin cannot contain credentials.");
  assert.equal(parsed.pathname, "/", "Candidate public origin must be an origin.");
  assert.equal(parsed.search, "", "Candidate public origin cannot contain a query.");
  assert.equal(parsed.hash, "", "Candidate public origin cannot contain a fragment.");
  assert.equal(value, `${parsed.origin}/`, "Candidate public origin must use canonical form ending in /.");
  return value;
}

function checkReleaseRequest(env = process.env) {
  const authority = releaseAuthority(env);
  assert.equal(env.OC_CANDIDATE_VERSION, sourceVersion,
    `Candidate ${env.OC_CANDIDATE_VERSION || "(missing)"} differs from desktop source ${sourceVersion}.`);
  const releaseNote = String(env.OC_CANDIDATE_RELEASE_NOTE || "").trim();
  assert(releaseNote.length >= 1 && releaseNote.length <= 500, "Candidate release note must contain 1-500 characters.");
  const metadata = releaseMetadata({
    releaseUrl: env.OC_DESKTOP_PERSONAL_RELEASE_URL,
    installerImage: env.OC_DESKTOP_PERSONAL_INSTALLER_IMAGE,
    installerVersion: env.OC_DESKTOP_PERSONAL_INSTALLER_VERSION,
    officialHome: env.OC_DESKTOP_OFFICIAL_HOME,
  });
  return { version: sourceVersion, publicOrigin: canonicalPublicOrigin(env.OC_DESKTOP_PUBLIC_ORIGIN),
    metadata, releaseNote, authority: authority.kind };
}

if (require.main === module) {
  try {
    const result = checkReleaseRequest();
    console.log(`Release request accepted for OC ${result.version} at ${result.publicOrigin} by ${result.authority}.`);
  } catch (error) {
    console.error(`FAIL: signed desktop release request: ${error.message}`);
    process.exitCode = 1;
  }
}

module.exports = { canonicalPublicOrigin, checkReleaseRequest };
