"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const { mkdir, rm, writeFile } = require("node:fs/promises");
const path = require("node:path");

const desktop = path.resolve(__dirname, "..");
const output = path.join(desktop, "release-inputs");
const semver = /^\d+\.\d+\.\d+(?:-[0-9A-Za-z]+(?:[.-][0-9A-Za-z]+)*)?$/;
const targets = Object.freeze({
  "linux:x64": { platform: "linux", arch: "x64" },
  "windows:x64": { platform: "win32", arch: "x64" },
  "macos:x64": { platform: "darwin", arch: "x64" },
  "macos:arm64": { platform: "darwin", arch: "arm64" },
});

function credentialFreeHttps(value, { originOnly = false } = {}) {
  const parsed = new URL(value);
  assert.equal(parsed.protocol, "https:", "Release coordinates must use HTTPS.");
  assert.equal(parsed.username, "", "Release coordinates cannot contain credentials.");
  assert.equal(parsed.password, "", "Release coordinates cannot contain credentials.");
  assert.equal(parsed.search, "", "Release coordinates cannot contain a query.");
  assert.equal(parsed.hash, "", "Release coordinates cannot contain a fragment.");
  if (originOnly) assert.equal(parsed.pathname, "/", "Official Home must be an origin.");
  return parsed.toString();
}

function targetAsset(target, platform = process.platform, arch = process.arch) {
  const selected = targets[target];
  assert(selected, "Target must be linux:x64, windows:x64, macos:x64, or macos:arm64.");
  assert.equal(`${platform}:${arch}`, `${selected.platform}:${selected.arch}`,
    `Release input target ${target} does not match native runner ${platform}:${arch}.`);
  return selected;
}

function releaseMetadata({ releaseUrl, installerImage, installerVersion, officialHome }) {
  assert(semver.test(installerVersion), "Personal installer version must be SemVer.");
  assert(/^oc\.enjoyapier\.cloud\/contextoctopus\/personal\/installer@sha256:[a-f0-9]{64}$/.test(installerImage),
    "Personal installer image must use the official digest-pinned OC registry coordinate.");
  const approvedReleaseUrl = credentialFreeHttps(releaseUrl);
  const parsedReleaseUrl = new URL(approvedReleaseUrl);
  assert(["releases.contextoctopus.com", "oc.enjoyapier.cloud"].includes(parsedReleaseUrl.hostname),
    "Personal release URL must use an approved public release host.");
  assert.equal(parsedReleaseUrl.pathname,
    `/releases/personal/${installerVersion}/contextoctopus-personal-${installerVersion}.tar.gz`,
    "Personal release URL must be the exact immutable versioned archive path.");
  return {
    releaseUrl: approvedReleaseUrl,
    installerImage,
    installerVersion,
    officialHome: credentialFreeHttps(officialHome, { originOnly: true }),
  };
}

function parseArgs(argv) {
  const values = {};
  for (let index = 0; index < argv.length; index += 2) {
    const name = argv[index];
    const value = argv[index + 1];
    assert(name?.startsWith("--") && value && !value.startsWith("--"), `Invalid argument near ${name || "end"}.`);
    assert(!Object.hasOwn(values, name.slice(2)), `Duplicate argument ${name}.`);
    values[name.slice(2)] = value;
  }
  for (const name of ["target", "release-url", "installer-image", "installer-version", "official-home"]) {
    assert(values[name], `Missing --${name}.`);
  }
  assert.equal(Object.keys(values).length, 5, "Unknown release-input argument.");
  return values;
}

function valuesFromEnvironment(env) {
  const values = {
    target: env.OC_DESKTOP_RELEASE_TARGET,
    "release-url": env.OC_DESKTOP_PERSONAL_RELEASE_URL,
    "installer-image": env.OC_DESKTOP_PERSONAL_INSTALLER_IMAGE,
    "installer-version": env.OC_DESKTOP_PERSONAL_INSTALLER_VERSION,
    "official-home": env.OC_DESKTOP_OFFICIAL_HOME,
  };
  for (const [name, value] of Object.entries(values)) assert(value, `Missing release environment for ${name}.`);
  return values;
}

async function prepare(values, platform = process.platform, arch = process.arch) {
  targetAsset(values.target, platform, arch);
  assert(!fs.existsSync(output), "frontend/client/host/release-inputs already exists; use a clean checkout for a release build.");
  await mkdir(output, { recursive: true, mode: 0o700 });
  try {
    const metadata = releaseMetadata({
      releaseUrl: values["release-url"],
      installerImage: values["installer-image"],
      installerVersion: values["installer-version"],
      officialHome: values["official-home"],
    });
    await writeFile(path.join(output, "personal-release.json"), `${JSON.stringify(metadata, null, 2)}\n`, { flag: "wx", mode: 0o600 });
    const receipt = {
      schema: "oc.desktop-release-inputs/2",
      target: values.target,
      signature_verifier: "embedded-contextoctopus-ed25519-public-key",
      metadata,
    };
    await writeFile(path.join(output, "receipt.json"), `${JSON.stringify(receipt, null, 2)}\n`, { flag: "wx", mode: 0o600 });
    return receipt;
  } catch (error) {
    await rm(output, { recursive: true, force: true });
    throw error;
  }
}

if (require.main === module) {
  Promise.resolve().then(() => process.argv.length > 2 ? parseArgs(process.argv.slice(2)) : valuesFromEnvironment(process.env))
    .then((values) => prepare(values)).then((receipt) => {
      console.log(`Prepared ${receipt.target} release inputs with the embedded ContextOctopus release key.`);
    }).catch((error) => {
      console.error(`FAIL: prepare desktop release inputs: ${error.message}`);
      process.exitCode = 1;
    });
}

module.exports = { parseArgs, prepare, releaseMetadata, targetAsset, targets, valuesFromEnvironment };
