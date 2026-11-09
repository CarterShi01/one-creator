"use strict";

const { test } = require("node:test");
const assert = require("node:assert/strict");
const { parseArgs, releaseMetadata, targetAsset, valuesFromEnvironment } = require("../scripts/prepare-release-inputs.cjs");
const { releaseArtifactPaths } = require("../scripts/verify-release-artifact.cjs");
const { checkReleaseEnvironment } = require("../scripts/check-release-environment.cjs");
const { canonicalPublicOrigin, checkReleaseRequest } = require("../scripts/check-release-request.cjs");
const { checkOwnedReleaseSource } = require("../scripts/check-owned-release-source.cjs");
const desktopVersion = require("../package.json").version;

const fixture = {
  releaseUrl: "https://releases.contextoctopus.com/releases/personal/1.2.3/contextoctopus-personal-1.2.3.tar.gz",
  installerImage: `oc.enjoyapier.cloud/contextoctopus/personal/installer@sha256:${"a".repeat(64)}`,
  installerVersion: "1.2.3",
  officialHome: "https://oc.enjoyapier.cloud/",
};

test("release inputs use embedded OC trust and require the native architecture", () => {
  assert.equal(targetAsset("linux:x64", "linux", "x64").platform, "linux");
  assert.equal(targetAsset("windows:x64", "win32", "x64").arch, "x64");
  assert.equal(targetAsset("macos:x64", "darwin", "x64").platform, "darwin");
  assert.equal(targetAsset("macos:arm64", "darwin", "arm64").arch, "arm64");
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
    { ...fixture, installerImage: "oc.enjoyapier.cloud/contextoctopus/personal/installer:latest" },
    { ...fixture, installerVersion: "latest" },
    { ...fixture, officialHome: "https://oc.enjoyapier.cloud/account" },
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
    CI: "true", GITHUB_ACTIONS: "true", GITHUB_REF: "refs/heads/master", OC_CANDIDATE_VERSION: desktopVersion,
    CSC_LINK: "fixture", CSC_KEY_PASSWORD: "fixture",
  };
  assert.deepEqual(checkReleaseEnvironment(common, "win32", "x64"), {
    version: desktopVersion, platform: "win32", arch: "x64", authority: "github-actions",
  });
  assert.equal(checkReleaseEnvironment({ ...common, APPLE_ID: "fixture", APPLE_APP_SPECIFIC_PASSWORD: "fixture",
    APPLE_TEAM_ID: "fixture" }, "darwin", "arm64").arch, "arm64");
  const owned = { OC_DESKTOP_RELEASE_AUTHORITY: "operator-owned", OC_DESKTOP_SOURCE_REF: "refs/heads/master",
    OC_DESKTOP_EPHEMERAL_BUILD: "YES", OC_CANDIDATE_VERSION: desktopVersion,
    CSC_LINK: "fixture", CSC_KEY_PASSWORD: "fixture" };
  assert.equal(checkReleaseEnvironment(owned, "win32", "x64").authority, "operator-owned");
  assert.throws(() => checkReleaseEnvironment({ ...owned, OC_DESKTOP_EPHEMERAL_BUILD: "NO" }, "win32", "x64"),
    /disposable/);
  assert.throws(() => checkReleaseEnvironment({ ...owned, OC_DESKTOP_SOURCE_REF: "refs/heads/feature" }, "win32", "x64"),
    /master/);
  assert.throws(() => checkReleaseEnvironment({ ...common, OC_CANDIDATE_VERSION: "0.2.1" }, "win32", "x64"), /differs/);
  assert.throws(() => checkReleaseEnvironment({ ...common, GITHUB_REF: "refs/heads/feature" }, "win32", "x64"), /master/);
  assert.throws(() => checkReleaseEnvironment({ ...common, GITHUB_ACTIONS: "false" }, "win32", "x64"), /release authority/);
  assert.throws(() => checkReleaseEnvironment(common, "darwin", "x64"), /APPLE_ID/);
  assert.throws(() => checkReleaseEnvironment(common, "linux", "x64"), /Unsupported/);
});

test("operator-owned builders prove a clean exact master source before restoring dependencies", () => {
  const sourceSha = "a".repeat(40);
  const env = { OC_DESKTOP_RELEASE_AUTHORITY: "operator-owned", OC_DESKTOP_SOURCE_REF: "refs/heads/master",
    OC_DESKTOP_EPHEMERAL_BUILD: "YES", OC_DESKTOP_SOURCE_SHA: sourceSha };
  const outputs = new Map([
    ["rev-parse HEAD", sourceSha],
    ["status --porcelain=v1 --untracked-files=all", ""],
    ["symbolic-ref --quiet HEAD", "refs/heads/master"],
  ]);
  const git = (_root, args) => outputs.get(args.join(" "));
  assert.deepEqual(checkOwnedReleaseSource(env, "/owned-checkout", git), {
    authority: "operator-owned", sourceSha, sourceRef: "refs/heads/master", checkout: "refs/heads/master",
  });
  assert.throws(() => checkOwnedReleaseSource({ ...env, OC_DESKTOP_SOURCE_SHA: "b".repeat(40) },
    "/owned-checkout", git), /approved source SHA/);
  const dirty = (_root, args) => args[0] === "status" ? "?? local.txt" : outputs.get(args.join(" "));
  assert.throws(() => checkOwnedReleaseSource(env, "/owned-checkout", dirty), /must be clean/);
  const feature = (_root, args) => args[0] === "symbolic-ref" ? "refs/heads/feature" : outputs.get(args.join(" "));
  assert.throws(() => checkOwnedReleaseSource(env, "/owned-checkout", feature), /master or detached/);
});

test("signed candidate request rejects mutable or ambiguous publication coordinates before native builds", () => {
  const env = {
    GITHUB_ACTIONS: "true",
    CI: "true",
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
  assert.equal(checkReleaseRequest({ ...env, GITHUB_ACTIONS: undefined, CI: undefined, GITHUB_REF: undefined,
    OC_DESKTOP_RELEASE_AUTHORITY: "operator-owned", OC_DESKTOP_SOURCE_REF: "refs/heads/master" }).authority,
  "operator-owned");
  assert.equal(canonicalPublicOrigin(env.OC_DESKTOP_PUBLIC_ORIGIN), env.OC_DESKTOP_PUBLIC_ORIGIN);
  assert.throws(() => checkReleaseRequest({ ...env, OC_DESKTOP_PUBLIC_ORIGIN: "https://oc.enjoyapier.cloud" }), /ending in/);
  assert.throws(() => checkReleaseRequest({ ...env, OC_CANDIDATE_RELEASE_NOTE: "" }), /release note/);
  assert.throws(() => checkReleaseRequest({ ...env, OC_DESKTOP_PERSONAL_INSTALLER_IMAGE: "image:latest" }), /digest-pinned/);
});
