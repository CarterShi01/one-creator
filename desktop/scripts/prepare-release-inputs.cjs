"use strict";

const assert = require("node:assert/strict");
const { createHash } = require("node:crypto");
const fs = require("node:fs");
const { mkdir, rename, rm, writeFile, chmod } = require("node:fs/promises");
const { Readable, Transform } = require("node:stream");
const { pipeline } = require("node:stream/promises");
const path = require("node:path");

const desktop = path.resolve(__dirname, "..");
const output = path.join(desktop, "release-inputs");
const semver = /^\d+\.\d+\.\d+(?:-[0-9A-Za-z]+(?:[.-][0-9A-Za-z]+)*)?$/;
const digestPattern = /^[a-f0-9]{64}$/;
const cosignVersion = "v3.1.4";
const releaseBase = `https://github.com/sigstore/cosign/releases/download/${cosignVersion}`;
const license = {
  url: `https://raw.githubusercontent.com/sigstore/cosign/${cosignVersion}/LICENSE`,
  sha256: "c71d239df91726fc519c6eb72d318ec65820627232b2f796219e87dcf35d0ab4",
  filename: "COSIGN-LICENSE",
  maxBytes: 1024 * 1024,
};
const assets = {
  "linux:x64": {
    platform: "linux", arch: "x64", filename: "cosign",
    sourceName: "cosign-linux-amd64",
    sha256: "424e2c97d0b45fd7a6b608a87f090f35633f4c23ece5f092d48bba11aaf4bbfa",
  },
  "windows:x64": {
    platform: "win32", arch: "x64", filename: "cosign.exe",
    sourceName: "cosign-windows-amd64.exe",
    sha256: "cbe953787074611f1334cbf37dc1cf953995bb8c45398eb4fc7bb781d29c1f2a",
  },
  "macos:x64": {
    platform: "darwin", arch: "x64", filename: "cosign",
    sourceName: "cosign-darwin-amd64",
    sha256: "9d1e4abe2b6be279ed0d2ff706fde1ccd738747c834e3e6d44039c238867334f",
  },
  "macos:arm64": {
    platform: "darwin", arch: "arm64", filename: "cosign",
    sourceName: "cosign-darwin-arm64",
    sha256: "9f9b8cd557cf2e5b3df3373a00baa005a86b02391e3e06dd0ce37b3a1533d3a4",
  },
};
for (const value of Object.values(assets)) value.url = `${releaseBase}/${value.sourceName}`;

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
  const asset = assets[target];
  assert(asset, "Target must be linux:x64, windows:x64, macos:x64, or macos:arm64.");
  assert.equal(`${platform}:${arch}`, `${asset.platform}:${asset.arch}`,
    `Release input target ${target} does not match native runner ${platform}:${arch}.`);
  return asset;
}

function releaseMetadata({ releaseUrl, installerImage, installerVersion, officialHome, cosignSha256 }) {
  assert(semver.test(installerVersion), "Personal installer version must be SemVer.");
  assert(/^ghcr\.io\/cartershi01\/contextoctopus-personal-installer@sha256:[a-f0-9]{64}$/.test(installerImage),
    "Personal installer image must be the approved digest-pinned GHCR coordinate.");
  assert(digestPattern.test(cosignSha256), "Cosign SHA-256 is invalid.");
  const approvedReleaseUrl = credentialFreeHttps(releaseUrl);
  const parsedReleaseUrl = new URL(approvedReleaseUrl);
  assert(["releases.contextoctopus.com", "oc.enjoyapier.cloud"].includes(parsedReleaseUrl.hostname),
    "Personal release URL must use an approved public release host.");
  assert.equal(parsedReleaseUrl.pathname,
    `/releases/personal/${installerVersion}/contextoctopus-personal-${installerVersion}.tar.gz`,
    "Personal release URL must be the exact immutable versioned archive path.");
  return {
    releaseUrl: approvedReleaseUrl,
    cosignSha256,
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

async function downloadPinned(url, destination, expectedSha256, maxBytes) {
  const response = await fetch(url, { redirect: "follow", signal: AbortSignal.timeout(120_000) });
  assert(response.ok && response.body, `Pinned release input download failed with HTTP ${response.status}.`);
  const final = new URL(response.url);
  assert(["github.com", "release-assets.githubusercontent.com", "objects.githubusercontent.com", "raw.githubusercontent.com"].includes(final.hostname),
    `Pinned release input redirected to an unapproved host: ${final.hostname}`);
  const hash = createHash("sha256");
  let bytes = 0;
  const meter = new Transform({
    transform(chunk, _encoding, callback) {
      bytes += chunk.length;
      if (bytes > maxBytes) return callback(new Error("Pinned release input exceeded its size limit."));
      hash.update(chunk);
      callback(null, chunk);
    },
  });
  const temporary = `${destination}.download`;
  await pipeline(Readable.fromWeb(response.body), meter, fs.createWriteStream(temporary, { flags: "wx", mode: 0o600 }));
  const actual = hash.digest("hex");
  assert.equal(actual, expectedSha256, `Pinned release input SHA-256 changed: ${path.basename(destination)}.`);
  await rename(temporary, destination);
  return { bytes, sha256: actual, url };
}

async function prepare(values, platform = process.platform, arch = process.arch) {
  const asset = targetAsset(values.target, platform, arch);
  assert(!fs.existsSync(output), "desktop/release-inputs already exists; use a clean checkout for a release build.");
  await mkdir(path.join(output, "tools"), { recursive: true, mode: 0o700 });
  try {
    const verifier = path.join(output, "tools", asset.filename);
    const notice = path.join(output, "tools", license.filename);
    const verifierReceipt = await downloadPinned(asset.url, verifier, asset.sha256, 250 * 1024 * 1024);
    const licenseReceipt = await downloadPinned(license.url, notice, license.sha256, license.maxBytes);
    if (platform !== "win32") await chmod(verifier, 0o755);
    const metadata = releaseMetadata({
      releaseUrl: values["release-url"],
      installerImage: values["installer-image"],
      installerVersion: values["installer-version"],
      officialHome: values["official-home"],
      cosignSha256: verifierReceipt.sha256,
    });
    await writeFile(path.join(output, "personal-release.json"), `${JSON.stringify(metadata, null, 2)}\n`, { flag: "wx", mode: 0o600 });
    const receipt = {
      schema: "oc.desktop-release-inputs/1",
      target: values.target,
      cosign_version: cosignVersion,
      verifier: verifierReceipt,
      license: licenseReceipt,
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
    console.log(`Prepared ${receipt.target} release inputs with Cosign ${receipt.cosign_version}.`);
  }).catch((error) => {
    console.error(`FAIL: prepare desktop release inputs: ${error.message}`);
    process.exitCode = 1;
  });
}

module.exports = { assets, cosignVersion, license, parseArgs, prepare, releaseMetadata, targetAsset, valuesFromEnvironment };
