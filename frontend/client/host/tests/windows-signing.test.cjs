"use strict";

const { test } = require("node:test");
const assert = require("node:assert/strict");
const { checkReleaseEnvironment } = require("../scripts/check-release-environment.cjs");
const { timestampServer, windowsSigningAuthority, windowsSigntoolOptions } = require("../scripts/windows-signing.cjs");

const thumbprint = "A1".repeat(20);

test("Windows release signing prefers an exact certificate-store/HSM identity", () => {
  const authority = windowsSigningAuthority({ OC_WINDOWS_CERTIFICATE_SHA1: thumbprint.toLowerCase() });
  assert.deepEqual(authority, { kind: "certificate-store", certificateSha1: thumbprint });
  assert.deepEqual(windowsSigntoolOptions({ OC_WINDOWS_CERTIFICATE_SHA1: thumbprint }).options, {
    certificateSha1: thumbprint,
    signingHashAlgorithms: ["sha256"],
  });
});

test("PKCS#12 remains a complete compatibility pair and secrets are not returned", () => {
  assert.deepEqual(windowsSigningAuthority({ WIN_CSC_LINK: "C:\\private\\oc.pfx", WIN_CSC_KEY_PASSWORD: "secret" }),
    { kind: "pkcs12-file" });
  assert.throws(() => windowsSigningAuthority({ WIN_CSC_LINK: "C:\\private\\oc.pfx" }), /KEY_PASSWORD/);
  assert.throws(() => windowsSigningAuthority({ WIN_CSC_KEY_PASSWORD: "secret" }), /CSC_LINK/);
});

test("ambiguous, malformed and absent Windows signing identities fail closed", () => {
  assert.throws(() => windowsSigningAuthority({}), /Authenticode identity/);
  assert.throws(() => windowsSigningAuthority({ OC_WINDOWS_CERTIFICATE_SHA1: "ABC" }), /40-hex/);
  assert.throws(() => windowsSigningAuthority({
    OC_WINDOWS_CERTIFICATE_SHA1: thumbprint,
    CSC_LINK: "certificate.pfx",
    CSC_KEY_PASSWORD: "secret",
  }), /cannot be combined/);
  assert.equal(windowsSigningAuthority({}, { required: false }), null);
});

test("only a credential-free HTTP(S) RFC 3161 endpoint is accepted", () => {
  assert.equal(timestampServer("https://timestamp.example.test/rfc3161"),
    "https://timestamp.example.test/rfc3161");
  assert.throws(() => timestampServer("file:///timestamp"), /HTTP or HTTPS/);
  assert.throws(() => timestampServer("https://user:secret@example.test/"), /credentials/);
});

test("the operator-owned Windows environment reports the selected provider-neutral signing mode", () => {
  const result = checkReleaseEnvironment({
    OC_DESKTOP_RELEASE_AUTHORITY: "operator-owned",
    OC_DESKTOP_SOURCE_REF: "refs/heads/master",
    OC_DESKTOP_EPHEMERAL_BUILD: "YES",
    OC_CANDIDATE_VERSION: require("../package.json").version,
    OC_WINDOWS_CERTIFICATE_SHA1: thumbprint,
  }, "win32", "x64");
  assert.equal(result.authority, "operator-owned");
  assert.equal(result.signing, "certificate-store");
});
