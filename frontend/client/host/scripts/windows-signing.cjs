"use strict";

const assert = require("node:assert/strict");

function value(env, primary, fallback) {
  const preferred = String(env[primary] || "").trim();
  const legacy = String(env[fallback] || "").trim();
  if (preferred && legacy) {
    assert.equal(preferred, legacy, `${primary} and ${fallback} identify different Windows signing credentials.`);
  }
  return preferred || legacy;
}

function thumbprint(raw) {
  const normalized = String(raw || "").replace(/[\s:]/g, "").toUpperCase();
  assert(/^[A-F0-9]{40}$/.test(normalized),
    "OC_WINDOWS_CERTIFICATE_SHA1 must be the exact 40-hex thumbprint of the Authenticode certificate.");
  return normalized;
}

function timestampServer(raw) {
  const input = String(raw || "").trim();
  if (!input) return undefined;
  const parsed = new URL(input);
  assert(["http:", "https:"].includes(parsed.protocol), "The RFC 3161 timestamp service must use HTTP or HTTPS.");
  assert.equal(parsed.username, "", "The RFC 3161 timestamp URL cannot contain credentials.");
  assert.equal(parsed.password, "", "The RFC 3161 timestamp URL cannot contain credentials.");
  assert.equal(parsed.hash, "", "The RFC 3161 timestamp URL cannot contain a fragment.");
  return input;
}

// Direct website distribution needs Authenticode, but it does not need the
// Microsoft Store or a particular cloud vendor. The preferred release-machine
// path selects a certificate whose private key is exposed through the Windows
// certificate store (normally by a hardware token/HSM/KSP). A PKCS#12 file is
// retained only as an electron-builder-compatible fallback.
function windowsSigningAuthority(env = process.env, { required = true } = {}) {
  const storeIdentity = String(env.OC_WINDOWS_CERTIFICATE_SHA1 || "").trim();
  const certificate = value(env, "WIN_CSC_LINK", "CSC_LINK");
  const password = value(env, "WIN_CSC_KEY_PASSWORD", "CSC_KEY_PASSWORD");

  if (storeIdentity) {
    assert(!certificate && !password,
      "Windows certificate-store signing cannot be combined with PKCS#12 signing credentials.");
    return { kind: "certificate-store", certificateSha1: thumbprint(storeIdentity) };
  }
  if (certificate || password) {
    assert(certificate, "PKCS#12 Windows signing requires WIN_CSC_LINK (or CSC_LINK).");
    assert(password, "PKCS#12 Windows signing requires WIN_CSC_KEY_PASSWORD (or CSC_KEY_PASSWORD).");
    return { kind: "pkcs12-file" };
  }
  assert(!required,
    "Production Windows release requires an Authenticode identity: set OC_WINDOWS_CERTIFICATE_SHA1 for a certificate-store/HSM key, or provide the PKCS#12 compatibility variables.");
  return null;
}

function windowsSigntoolOptions(env = process.env, { required = true } = {}) {
  const authority = windowsSigningAuthority(env, { required });
  if (!authority) return null;
  const options = { signingHashAlgorithms: ["sha256"] };
  if (authority.kind === "certificate-store") options.certificateSha1 = authority.certificateSha1;
  const timestamp = timestampServer(env.OC_WINDOWS_RFC3161_TIMESTAMP_URL);
  if (timestamp) options.rfc3161TimeStampServer = timestamp;
  return { authority, options };
}

module.exports = { timestampServer, windowsSigningAuthority, windowsSigntoolOptions };
