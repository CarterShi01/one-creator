import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { createHash } from "node:crypto";
import { mkdtemp, mkdir, readFile, readlink, rm, symlink, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import test from "node:test";
import {
  canonicalCandidateOrigin, manifestRelative, publicationDistChecksums, sealCoordinates, sealPublicationCandidate,
  verifyPublicationCandidate,
} from "../scripts/release-candidate-publication.mjs";
import { checkStagingCandidate, stagingAllowedHosts, stagingDeployHost, stagingOrigin } from "../scripts/check-staging-candidate.mjs";

const sourceSha = "a".repeat(40);
const runId = "123456";
const version = "1.2.3";
const origin = "https://staging.example.test/";
const remoteInstaller = fileURLToPath(new URL("../operations/install-staging-candidate.sh", import.meta.url));

test("publication sealing accepts operator-owned or GitHub producer coordinates", () => {
  assert.deepEqual(sealCoordinates({ OC_DESKTOP_RELEASE_AUTHORITY: "operator-owned",
    OC_DESKTOP_SOURCE_REF: "refs/heads/master", OC_DESKTOP_SOURCE_SHA: sourceSha,
    OC_DESKTOP_BUILD_ID: runId }), { authority: "operator-owned", sourceSha, runId });
  assert.deepEqual(sealCoordinates({ GITHUB_ACTIONS: "true", CI: "true", GITHUB_REF: "refs/heads/master",
    GITHUB_SHA: sourceSha, GITHUB_RUN_ID: runId }), { authority: "github-actions", sourceSha, runId });
  assert.throws(() => sealCoordinates({ OC_DESKTOP_RELEASE_AUTHORITY: "operator-owned",
    OC_DESKTOP_SOURCE_REF: "refs/heads/master", OC_DESKTOP_SOURCE_SHA: sourceSha,
    OC_DESKTOP_BUILD_ID: "0" }), /positive integer/);
});

function descriptor() {
  const artifacts = [
    ["windows", "x64", `OC-${version}-win-x64.exe`, "application/vnd.microsoft.portable-executable", "authenticode"],
    ["macos", "arm64", `OC-${version}-mac-arm64.zip`, "application/zip", "developer-id-notarized"],
    ["macos", "x64", `OC-${version}-mac-x64.zip`, "application/zip", "developer-id-notarized"],
  ].map(([platform, arch, filename, contentType, signing], index) => ({
    platform, arch, filename, size: index + 2, sha256: "0".repeat(64), contentType, signing,
  }));
  return { schemaVersion: 2, product: "OC", scope: "all-desktop", version, channel: "release-candidate",
    label: "RELEASE CANDIDATE", releaseNotes: ["Candidate fixture."], artifacts };
}

async function fixture() {
  const root = await mkdtemp(join(tmpdir(), "oc-publication-candidate-"));
  const release = descriptor();
  for (const artifact of release.artifacts) {
    const value = Buffer.alloc(artifact.size, artifact.arch === "x64" ? 1 : 2);
    artifact.sha256 = (await import("node:crypto")).createHash("sha256").update(value).digest("hex");
    const target = join(root, "dist", "downloads", "oc", version, artifact.filename);
    await mkdir(dirname(target), { recursive: true });
    await writeFile(target, value);
  }
  const catalog = { ...release, artifacts: release.artifacts.map((artifact) => ({
    ...artifact, available: true, url: `/downloads/oc/${version}/${artifact.filename}`,
  })) };
  for (const [path, value] of [
    ["downloads/release.json", JSON.stringify(release)],
    ["dist/downloads/catalog.json", JSON.stringify(catalog)],
    ["dist/index.html", "<h1>candidate</h1>"],
    ["operations/contextoctopus.unified.nginx.conf", "# candidate unified"],
    ["operations/contextoctopus.fallback.nginx.conf", "# candidate fallback"],
    ["operations/contextoctopus.staging.nginx.conf", "# candidate staging"],
  ]) {
    const target = join(root, path);
    await mkdir(dirname(target), { recursive: true });
    await writeFile(target, value);
  }
  return root;
}

async function remoteFixture({ corrupt = false } = {}) {
  const root = await mkdtemp(join(tmpdir(), "oc-staging-remote-test-"));
  await mkdir(join(root, "releases", "previous"), { recursive: true });
  await mkdir(join(root, "receipts"), { recursive: true });
  await mkdir(join(root, "upload", "downloads"), { recursive: true });
  await writeFile(join(root, "releases", "previous", "index.html"), "previous");
  await symlink("releases/previous", join(root, "current"));
  const files = [["index.html", "candidate"], ["downloads/catalog.json", '{"candidate":true}']];
  for (const [path, value] of files) await writeFile(join(root, "upload", path), value);
  const checksums = files.map(([path, value]) => `${createHash("sha256").update(value).digest("hex")}  ${path}`).join("\n");
  await writeFile(join(root, "upload", ".oc-dist.sha256"), `${checksums}\n`);
  await writeFile(join(root, "upload", ".oc-publication.json"), '{"sealed":true}\n');
  if (corrupt) await writeFile(join(root, "upload", "index.html"), "changed-after-seal");
  return root;
}

function runRemoteInstaller(root, candidateId) {
  return spawnSync("bash", [remoteInstaller], {
    encoding: "utf8",
    env: { ...process.env, OC_STAGING_REMOTE_TEST_MODE: "1", OC_STAGING_REMOTE_ROOT: root,
      CANDIDATE_ID: candidateId, REMOTE_STAGE: join(root, "upload") },
  });
}

test("publication candidate seals and independently reverifies exact artifact-first bytes", async (t) => {
  const root = await fixture();
  t.after(() => rm(root, { recursive: true, force: true }));
  const manifest = await sealPublicationCandidate({ candidateRoot: root, sourceSha, runId, publicOrigin: origin,
    createdAt: "2026-11-07T12:00:00.000Z" });
  assert.equal(manifest.candidate_id, `oc-${version}-${sourceSha.slice(0, 12)}-${runId}`);
  assert(manifest.files.some((item) => item.path.endsWith("win-x64.exe")));
  assert.deepEqual(JSON.parse(await readFile(join(root, manifestRelative), "utf8")), manifest);
  const verified = await verifyPublicationCandidate({ candidateRoot: root, expectedSourceSha: sourceSha,
    expectedRunId: runId, expectedVersion: version, expectedPublicOrigin: origin });
  assert.equal(verified.total_bytes, manifest.total_bytes);
  const checksums = await publicationDistChecksums({ candidateRoot: root, expectedSourceSha: sourceSha,
    expectedRunId: runId, expectedVersion: version, expectedPublicOrigin: origin });
  assert.deepEqual(checksums.trimEnd().split("\n"), manifest.files.filter((item) => item.path.startsWith("dist/"))
    .map((item) => `${item.sha256}  ${item.path.slice(5)}`));
});

test("publication verification rejects changed, extra, linked and misdirected candidates", async (t) => {
  const root = await fixture();
  t.after(() => rm(root, { recursive: true, force: true }));
  await sealPublicationCandidate({ candidateRoot: root, sourceSha, runId, publicOrigin: origin });
  await assert.rejects(() => verifyPublicationCandidate({ candidateRoot: root, expectedSourceSha: "b".repeat(40),
    expectedRunId: runId, expectedVersion: version, expectedPublicOrigin: origin }), /source SHA/);
  await writeFile(join(root, "dist", "unexpected.txt"), "extra");
  await assert.rejects(() => verifyPublicationCandidate({ candidateRoot: root, expectedSourceSha: sourceSha,
    expectedRunId: runId, expectedVersion: version, expectedPublicOrigin: origin }), /bytes differ/);
  await rm(join(root, "dist", "unexpected.txt"));
  const index = join(root, "dist", "index.html");
  await rm(index);
  await symlink(join(root, "downloads", "release.json"), index);
  await assert.rejects(() => verifyPublicationCandidate({ candidateRoot: root, expectedSourceSha: sourceSha,
    expectedRunId: runId, expectedVersion: version, expectedPublicOrigin: origin }), /symlink/);
});

test("candidate publication origin is explicit canonical HTTPS and never a path", () => {
  assert.equal(canonicalCandidateOrigin(origin), origin);
  for (const value of ["http://staging.example.test/", "https://staging.example.test", "https://staging.example.test/path",
    "https://user:secret@staging.example.test/"]) assert.throws(() => canonicalCandidateOrigin(value));
});

test("staging plan consumes only a sealed candidate and refuses production targets", async (t) => {
  const root = await fixture();
  t.after(() => rm(root, { recursive: true, force: true }));
  await sealPublicationCandidate({ candidateRoot: root, sourceSha, runId, publicOrigin: origin });
  const plan = await checkStagingCandidate({ candidateRoot: root, sourceSha, runId, version,
    candidatePublicOrigin: origin, stagingPublicOrigin: "https://candidate.example.test/", deployHost: "deploy@staging-host",
    allowedHosts: "candidate.example.test" });
  assert.equal(plan.rebuild_source, false);
  assert.equal(plan.production_targets_forbidden, true);
  assert.equal(plan.remote_root, "/var/www/contextoctopus-staging");
  for (const value of ["https://oc.enjoyapier.cloud/", "https://contextoctopus.com/",
    "https://www.contextoctopus.com/"]) assert.throws(() => stagingOrigin(value), /production/);
  assert.throws(() => stagingDeployHost("beijing-idea-factory"), /production/);
  assert.throws(() => stagingDeployHost("deploy@211.159.154.240"), /production/);
  assert.throws(() => stagingDeployHost("-oProxyCommand=bad"));
  assert.deepEqual(stagingAllowedHosts("candidate.example.test", "https://candidate.example.test/"), ["candidate.example.test"]);
  assert.throws(() => stagingAllowedHosts("other.example.test", "https://candidate.example.test/"), /does not include/);
  const linkedRoot = `${root}-linked`;
  await symlink(root, linkedRoot);
  t.after(() => rm(linkedRoot, { force: true }));
  await assert.rejects(() => checkStagingCandidate({ candidateRoot: linkedRoot, sourceSha, runId, version,
    candidatePublicOrigin: origin, stagingPublicOrigin: "https://candidate.example.test/", deployHost: "deploy@staging-host",
    allowedHosts: "candidate.example.test" }), /linked directory/);

  const operation = spawnSync("bash", [fileURLToPath(new URL("../operations/publish-staging-candidate.sh", import.meta.url))], {
    encoding: "utf8",
    env: {
      ...process.env,
      OC_STAGING_NODE: process.execPath,
      OC_STAGING_CANDIDATE_ROOT: root,
      OC_STAGING_SOURCE_SHA: sourceSha,
      OC_STAGING_RUN_ID: runId,
      OC_STAGING_VERSION: version,
      OC_CANDIDATE_PUBLIC_ORIGIN: origin,
      OC_STAGING_PUBLIC_ORIGIN: "https://candidate.example.test/",
      OC_STAGING_DEPLOY_HOST: "deploy@staging-host",
      OC_STAGING_ALLOWED_HOSTS: "candidate.example.test",
    },
  });
  assert.equal(operation.status, 0, operation.stderr);
  assert.match(operation.stdout, /PLAN: verified .* no network or remote state changed/);
});

test("remote staging install switches only verified bytes and preserves the previous release on failure", async (t) => {
  const success = await remoteFixture();
  const failure = await remoteFixture({ corrupt: true });
  t.after(() => Promise.all([success, failure].map((root) => rm(root, { recursive: true, force: true }))));

  const installed = runRemoteInstaller(success, "oc-1.2.3-success");
  assert.equal(installed.status, 0, installed.stderr);
  assert.equal(await readlink(join(success, "current")), "releases/oc-1.2.3-success");
  assert.equal(await readFile(join(success, "current", "index.html"), "utf8"), "candidate");
  assert.equal(await readFile(join(success, "receipts", "oc-1.2.3-success.json"), "utf8"), '{"sealed":true}\n');
  const duplicate = runRemoteInstaller(success, "oc-1.2.3-success");
  assert.notEqual(duplicate.status, 0, "An immutable candidate release cannot be overwritten.");
  assert.equal(await readlink(join(success, "current")), "releases/oc-1.2.3-success");

  const rejected = runRemoteInstaller(failure, "oc-1.2.3-corrupt");
  assert.notEqual(rejected.status, 0, "A checksum mismatch must fail publication.");
  assert.equal(await readlink(join(failure, "current")), "releases/previous");
  await assert.rejects(() => readFile(join(failure, "releases", "oc-1.2.3-corrupt", "index.html")));
  await assert.rejects(() => readFile(join(failure, "receipts", "oc-1.2.3-corrupt.json")));
});
