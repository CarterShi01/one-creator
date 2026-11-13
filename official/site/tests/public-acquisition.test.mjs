import assert from "node:assert/strict";
import { chmod, mkdtemp, readFile, rm, symlink, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import test from "node:test";
import { artifactHandoffPath, expectedCatalog, publicOrigin, releaseDescriptorPath, targetArtifact, verifyCatalog, websiteAdmissionCookie } from "../scripts/test-public-acquisition.mjs";

const release = JSON.parse(await readFile(new URL("../downloads/release.json", import.meta.url), "utf8"));

test("public acquisition accepts only an explicit approved HTTPS origin", () => {
  assert.equal(publicOrigin("https://oc.enjoyapier.cloud", ["oc.enjoyapier.cloud"]), "https://oc.enjoyapier.cloud");
  for (const value of [
    "http://oc.enjoyapier.cloud", "https://user:secret@oc.enjoyapier.cloud",
    "https://oc.enjoyapier.cloud/account", "https://oc.enjoyapier.cloud?next=/downloads",
    "https://attacker.test",
  ]) assert.throws(() => publicOrigin(value, ["oc.enjoyapier.cloud"]));
});

test("public acquisition pins a platform to the repository release descriptor", () => {
  assert.equal(targetArtifact(release, "windows:x64").filename, `OC-${release.version}-win-x64.exe`);
  assert.throws(() => targetArtifact(release, "macos:arm64"));
  assert.throws(() => targetArtifact(release, "macos:x64"));
  assert.throws(() => targetArtifact(release, "linux:x64"));
  assert.throws(() => targetArtifact(release, "windows:arm64"));
});

test("public acquisition rejects unavailable, redirected, or changed catalog entries", () => {
  const catalog = expectedCatalog(release);
  assert.doesNotThrow(() => verifyCatalog(release, catalog));
  for (const changed of [
    { ...catalog, artifacts: catalog.artifacts.map((value, index) => index ? value : { ...value, available: false, url: null }) },
    { ...catalog, artifacts: catalog.artifacts.map((value, index) => index ? value : { ...value, url: "https://actions.example.test/private" }) },
    { ...catalog, artifacts: catalog.artifacts.map((value, index) => index ? value : { ...value, size: value.size + 1 }) },
    { ...catalog, artifacts: catalog.artifacts.map((value, index) => index ? value : { ...value, sha256: "0".repeat(64) }) },
    { ...catalog, artifacts: catalog.artifacts.map((value, index) => index ? value : { ...value, contentType: "application/octet-stream" }) },
  ]) assert.throws(() => verifyCatalog(release, changed));
});

test("native handoff is explicit, full-download-only and pinned to the artifact filename", () => {
  const artifact = targetArtifact(release, "windows:x64");
  const directory = resolve("oc-native-handoff");
  assert.equal(artifactHandoffPath(directory, artifact, true), join(directory, artifact.filename));
  assert.equal(artifactHandoffPath("", artifact, false), null);
  assert.throws(() => artifactHandoffPath(directory, artifact, false), /FULL=1/);
  assert.throws(() => artifactHandoffPath(directory, { ...artifact, filename: "../escape.exe" }, true));
});

test("the outer website smoke imports only one secure unexpired browser cookie", async (t) => {
  const root = await mkdtemp(join(tmpdir(), "oc-public-preview-cookie-"));
  t.after(() => rm(root, { recursive: true, force: true }));
  const jar = join(root, "preview.cookies");
  const expires = Math.floor(Date.now() / 1000) + 3600;
  await writeFile(jar, ["# Netscape HTTP Cookie File", "#HttpOnly_oc.enjoyapier.cloud\tFALSE\t/\tTRUE\t" +
    `${expires}\toc_preview_access\tv1.fake-session-value`, ""].join("\n"));
  await chmod(jar, 0o600);
  const cookie = await websiteAdmissionCookie(jar, "https://oc.enjoyapier.cloud");
  assert.deepEqual(cookie, { name: "oc_preview_access", value: "v1.fake-session-value",
    url: "https://oc.enjoyapier.cloud/", expires, httpOnly: true, secure: true, sameSite: "Lax" });
  await assert.rejects(() => websiteAdmissionCookie(jar, "https://attacker.test"), /does not belong/);
  await writeFile(jar, "# Netscape HTTP Cookie File\n");
  await assert.rejects(() => websiteAdmissionCookie(jar, "https://oc.enjoyapier.cloud"), /exactly one/);
});

test("staging acquisition can consume only an explicit bounded regular descriptor", async (t) => {
  const root = await mkdtemp(join(tmpdir(), "oc-public-descriptor-"));
  t.after(() => rm(root, { recursive: true, force: true }));
  const descriptor = join(root, "release.json");
  await writeFile(descriptor, JSON.stringify(release));
  assert.equal(await releaseDescriptorPath(descriptor), descriptor);
  await assert.rejects(() => releaseDescriptorPath(`${root}/child/../release.json`), /normalized/);
  await assert.rejects(() => releaseDescriptorPath(join(root, "../release.json")));
  const linked = join(root, "linked.json");
  await symlink(descriptor, linked);
  await assert.rejects(() => releaseDescriptorPath(linked), /regular file/);
});
