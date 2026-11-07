"use strict";

const { test } = require("node:test");
const assert = require("node:assert/strict");
const { assets, cosignVersion, license, parseArgs, releaseMetadata, targetAsset, valuesFromEnvironment } = require("../scripts/prepare-release-inputs.cjs");
const { releaseArtifactPaths } = require("../scripts/verify-release-artifact.cjs");
const { checkReleaseEnvironment } = require("../scripts/check-release-environment.cjs");
const { canonicalPublicOrigin, checkReleaseRequest } = require("../scripts/check-release-request.cjs");
const desktopVersion = require("../package.json").version;

const fixture = {
  releaseUrl: "https://releases.contextoctopus.com/releases/personal/1.2.3/contextoctopus-personal-1.2.3.tar.gz",
  installerImage: `ghcr.io/cartershi01/contextoctopus-personal-installer@sha256:${"a".repeat(64)}`,
  installerVersion: "1.2.3",
  officialHome: "https://oc.enjoyapier.cloud/",
  cosignSha256: assets["windows:x64"].sha256,
};

test("release inputs pin one immutable verifier per verification and native architecture", () => {
  assert.equal(cosignVersion, "v3.1.4");
  assert.match(license.sha256, /^[a-f0-9]{64}$/);
  assert.equal(targetAsset("linux:x64", "linux", "x64").sourceName, "cosign-linux-amd64");
  assert.equal(targetAsset("windows:x64", "win32", "x64").filename, "cosign.exe");
  assert.equal(targetAsset("macos:x64", "darwin", "x64").sourceName, "cosign-darwin-amd64");
  assert.equal(targetAsset("macos:arm64", "darwin", "arm64").sourceName, "cosign-darwin-arm64");
  assert.throws(() => targetAsset("macos:arm64", "darwin", "x64"), /does not match/);
  assert.throws(() => targetAsset("linux:arm64", "linux", "arm64"), /Target must/);
  assert.match(releaseArtifactPaths("/desktop", "1.2.3", "win32", "x64").artifact, /OC-1\.2\.3-win-x64\.exe$/);
  assert.match(releaseArtifactPaths("/desktop", "1.2.3", "darwin", "arm64").artifact, /OC-1\.2\.3-mac-arm64\.zip$/);
  assert.throws(() => releaseArtifactPaths("/desktop", "1.2.3", "linux", "x64"), /unsupported/);
});

test("production release metadata accepts only public immutable coordinates", () => {
  assert.deepEqual(releaseMetadata(fixture), fixture);
  for (const changed of [
    { ...fixture, releaseUrl: "http://releases.example.test/release.tar.gz" },
    { ...fixture, releaseUrl: "https://user:secret@releases.example.test/release.tar.gz" },
    { ...fixture, releaseUrl: "https://releases.example.test/releases/personal/latest/contextoctopus-personal-1.2.3.tar.gz" },
    { ...fixture, releaseUrl: "https://attacker.example/releases/personal/1.2.3/contextoctopus-personal-1.2.3.tar.gz" },
    { ...fixture, installerImage: "ghcr.io/cartershi01/contextoctopus-personal-installer:latest" },
    { ...fixture, installerVersion: "latest" },
    { ...fixture, officialHome: "https://oc.enjoyapier.cloud/account" },
    { ...fixture, cosignSha256: "0" },
  ]) assert.throws(() => releaseMetadata(changed));
});

test("release-input CLI rejects missing, duplicate and unknown coordinates", () => {
  const args = [
    "--target", "windows:x64", "--release-url", fixture.releaseUrl,
    "--installer-image", fixture.installerImage, "--installer-version", fixture.installerVersion,
    "--official-home", fixture.officialHome,
  ];
  assert.equal(parseArgs(args).target, "windows:x64");
  assert.throws(() => parseArgs(args.slice(0, -2)), /official-home/);
  assert.throws(() => parseArgs([...args, "--target", "windows:x64"]), /Duplicate/);
  assert.throws(() => parseArgs([...args, "--extra", "value"]), /Unknown/);
  const env = {
    OC_DESKTOP_RELEASE_TARGET: "windows:x64",
    OC_DESKTOP_PERSONAL_RELEASE_URL: fixture.releaseUrl,
    OC_DESKTOP_PERSONAL_INSTALLER_IMAGE: fixture.installerImage,
    OC_DESKTOP_PERSONAL_INSTALLER_VERSION: fixture.installerVersion,
    OC_DESKTOP_OFFICIAL_HOME: fixture.officialHome,
  };
  assert.equal(valuesFromEnvironment(env).target, "windows:x64");
  delete env.OC_DESKTOP_PERSONAL_RELEASE_URL;
  assert.throws(() => valuesFromEnvironment(env), /release-url/);
});

test("signed candidate environment is master-only, version-coherent and platform-complete", () => {
  const common = {
    CI: "true", GITHUB_REF: "refs/heads/master", OC_CANDIDATE_VERSION: desktopVersion,
    CSC_LINK: "fixture", CSC_KEY_PASSWORD: "fixture",
  };
  assert.equal(checkReleaseEnvironment(common, "win32", "x64").platform, "win32");
  assert.equal(checkReleaseEnvironment({ ...common, APPLE_ID: "fixture", APPLE_APP_SPECIFIC_PASSWORD: "fixture",
    APPLE_TEAM_ID: "fixture" }, "darwin", "arm64").arch, "arm64");
  assert.throws(() => checkReleaseEnvironment({ ...common, OC_CANDIDATE_VERSION: "0.2.1" }, "win32", "x64"), /differs/);
  assert.throws(() => checkReleaseEnvironment({ ...common, GITHUB_REF: "refs/heads/feature" }, "win32", "x64"), /master/);
  assert.throws(() => checkReleaseEnvironment(common, "darwin", "x64"), /APPLE_ID/);
  assert.throws(() => checkReleaseEnvironment(common, "linux", "x64"), /Unsupported/);
});

test("signed candidate request rejects mutable or ambiguous publication coordinates before native builds", () => {
  const env = {
    GITHUB_REF: "refs/heads/master",
    OC_CANDIDATE_VERSION: desktopVersion,
    OC_CANDIDATE_RELEASE_NOTE: "Signed major-version candidate.",
    OC_DESKTOP_PERSONAL_RELEASE_URL: fixture.releaseUrl,
    OC_DESKTOP_PERSONAL_INSTALLER_IMAGE: fixture.installerImage,
    OC_DESKTOP_PERSONAL_INSTALLER_VERSION: fixture.installerVersion,
    OC_DESKTOP_OFFICIAL_HOME: fixture.officialHome,
    OC_DESKTOP_PUBLIC_ORIGIN: "https://oc.enjoyapier.cloud/",
  };
  assert.equal(checkReleaseRequest(env).version, desktopVersion);
  assert.equal(canonicalPublicOrigin(env.OC_DESKTOP_PUBLIC_ORIGIN), env.OC_DESKTOP_PUBLIC_ORIGIN);
  assert.throws(() => checkReleaseRequest({ ...env, OC_DESKTOP_PUBLIC_ORIGIN: "https://oc.enjoyapier.cloud" }), /ending in/);
  assert.throws(() => checkReleaseRequest({ ...env, OC_CANDIDATE_RELEASE_NOTE: "" }), /release note/);
  assert.throws(() => checkReleaseRequest({ ...env, OC_DESKTOP_PERSONAL_INSTALLER_IMAGE: "image:latest" }), /digest-pinned/);
});
