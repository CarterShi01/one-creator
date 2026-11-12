import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { createReadStream } from "node:fs";
import { lstat, mkdir, readFile, readdir, realpath, stat, writeFile } from "node:fs/promises";
import { dirname, isAbsolute, join, relative, resolve, sep } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { createRequire } from "node:module";
import { validateReleaseDescriptor } from "../src/release-contract.js";

const website = fileURLToPath(new URL("../", import.meta.url));
const require = createRequire(import.meta.url);
const { releaseAuthority } = require("../../../frontend/client/host/scripts/release-authority.cjs");
const manifestRelative = "test-results/release-candidate/publication.json";
const controlled = [
  "dist",
  "downloads/release.json",
  "operations/contextoctopus.unified.nginx.conf",
  "operations/contextoctopus.fallback.nginx.conf",
  "operations/contextoctopus.staging.nginx.conf",
];

function exactKeys(value, keys, label) {
  assert.deepEqual(Object.keys(value).sort(), [...keys].sort(), `${label} contains unexpected or missing fields.`);
}

export function canonicalCandidateOrigin(value) {
  const parsed = new URL(value);
  assert.equal(parsed.protocol, "https:", "Candidate publication origin must use HTTPS.");
  assert.equal(parsed.username, "", "Candidate publication origin cannot contain credentials.");
  assert.equal(parsed.password, "", "Candidate publication origin cannot contain credentials.");
  assert.equal(parsed.pathname, "/", "Candidate publication origin must be an origin.");
  assert.equal(parsed.search, "", "Candidate publication origin cannot contain a query.");
  assert.equal(parsed.hash, "", "Candidate publication origin cannot contain a fragment.");
  assert.equal(value, `${parsed.origin}/`, "Candidate publication origin must end in /.");
  return value;
}

async function digest(file) {
  const hash = createHash("sha256");
  for await (const chunk of createReadStream(file)) hash.update(chunk);
  return hash.digest("hex");
}

function inside(root, target, label) {
  const value = relative(root, target);
  assert(value && !value.startsWith(`..${sep}`) && value !== ".." && !isAbsolute(value), `${label} escaped the candidate root.`);
  return value.split(sep).join("/");
}

async function walk(root, relativePath, output) {
  const target = resolve(root, relativePath);
  const details = await lstat(target);
  assert(!details.isSymbolicLink(), `Candidate publication contains a symlink: ${relativePath}`);
  const resolved = await realpath(target);
  inside(root, resolved, relativePath);
  if (details.isDirectory()) {
    for (const name of (await readdir(target)).sort()) await walk(root, join(relativePath, name), output);
    return;
  }
  assert(details.isFile() && details.nlink === 1, `Candidate publication entry is not an owned regular file: ${relativePath}`);
  const before = await stat(target);
  const sha256 = await digest(target);
  const after = await stat(target);
  assert.equal(after.size, before.size, `Candidate publication file changed while hashing: ${relativePath}`);
  assert.equal(after.mtimeMs, before.mtimeMs, `Candidate publication timestamp changed while hashing: ${relativePath}`);
  output.push({ path: inside(root, resolved, relativePath), size: before.size, sha256 });
}

async function controlledFiles(candidateRoot) {
  const root = await realpath(resolve(candidateRoot));
  const files = [];
  for (const value of controlled) await walk(root, value, files);
  files.sort((left, right) => left.path.localeCompare(right.path));
  return { root, files };
}

function releaseShape(release) {
  return {
    schemaVersion: release.schemaVersion,
    product: release.product,
    scope: release.scope,
    version: release.version,
    channel: release.channel,
    label: release.label,
    releaseNotes: release.releaseNotes,
    artifacts: release.artifacts.map(({ platform, arch, filename, size, sha256, contentType, signing }) =>
      ({ platform, arch, filename, size, sha256, contentType, signing })),
  };
}

async function validateCandidatePayload(root, files) {
  const descriptorPath = resolve(root, "downloads/release.json");
  const catalogPath = resolve(root, "dist/downloads/catalog.json");
  const descriptor = validateReleaseDescriptor(JSON.parse(await readFile(descriptorPath, "utf8")));
  const catalog = validateReleaseDescriptor(JSON.parse(await readFile(catalogPath, "utf8")));
  assert.equal(descriptor.channel, "release-candidate", "Publication sealing accepts only a release-candidate descriptor.");
  assert.deepEqual(releaseShape(catalog), releaseShape(descriptor), "Built catalog differs from its candidate descriptor.");
  assert.deepEqual(await readdir(resolve(root, "dist/downloads/oc")), [catalog.version],
    "Candidate publication contains an unexpected native release directory.");
  assert.deepEqual((await readdir(resolve(root, "dist/downloads/oc", catalog.version))).sort(),
    catalog.artifacts.map((artifact) => artifact.filename).sort(),
    "Candidate publication native directory must contain exactly the descriptor-owned files.");
  const byPath = new Map(files.map((item) => [item.path, item]));
  for (const artifact of catalog.artifacts) {
    assert.equal(artifact.available, true, `Candidate publication is missing ${artifact.filename}.`);
    assert.equal(artifact.url, `/downloads/oc/${catalog.version}/${artifact.filename}`, `Candidate URL is not immutable: ${artifact.filename}`);
    assert(!Object.hasOwn(artifact, "unavailableReason"), `Available candidate has an unavailable reason: ${artifact.filename}`);
    const file = byPath.get(`dist${artifact.url}`);
    assert(file, `Candidate publication file is not sealed: ${artifact.filename}`);
    assert.equal(file.size, artifact.size, `Candidate publication size differs: ${artifact.filename}`);
    assert.equal(file.sha256, artifact.sha256, `Candidate publication digest differs: ${artifact.filename}`);
  }
  return {
    descriptor,
    descriptorSha256: byPath.get("downloads/release.json").sha256,
    catalogSha256: byPath.get("dist/downloads/catalog.json").sha256,
  };
}

function candidateIdentity(version, sourceSha, runId) {
  assert(/^[a-f0-9]{40}$/.test(sourceSha), "Candidate source SHA must contain 40 lowercase hexadecimal characters.");
  assert(/^[1-9][0-9]*$/.test(String(runId)), "Candidate workflow run ID must be a positive integer.");
  return `oc-${version}-${sourceSha.slice(0, 12)}-${runId}`;
}

function sealCoordinates(env = process.env) {
  const authority = releaseAuthority(env);
  if (authority.kind === "operator-owned") {
    const sourceSha = String(env.OC_DESKTOP_SOURCE_SHA || "");
    const runId = String(env.OC_DESKTOP_BUILD_ID || "");
    assert(/^[a-f0-9]{40}$/.test(sourceSha), "Operator-owned candidate requires an exact lowercase source SHA.");
    assert(/^[1-9][0-9]*$/.test(runId), "Operator-owned candidate build ID must be a positive integer.");
    return { authority: authority.kind, sourceSha, runId };
  }
  return { authority: authority.kind, sourceSha: env.GITHUB_SHA, runId: env.GITHUB_RUN_ID };
}

export async function sealPublicationCandidate({ candidateRoot = website, sourceSha, runId, publicOrigin,
  createdAt = new Date().toISOString(), output = manifestRelative }) {
  const origin = canonicalCandidateOrigin(publicOrigin);
  assert(Number.isFinite(Date.parse(createdAt)), "Candidate creation time must be an RFC3339 timestamp.");
  const { root, files } = await controlledFiles(candidateRoot);
  const payload = await validateCandidatePayload(root, files);
  const candidateId = candidateIdentity(payload.descriptor.version, sourceSha, String(runId));
  const manifest = {
    schema: "oc.desktop-publication-candidate/1",
    candidate_id: candidateId,
    created_at: createdAt,
    source_sha: sourceSha,
    workflow_run_id: String(runId),
    public_origin: origin,
    release: {
      version: payload.descriptor.version,
      channel: payload.descriptor.channel,
      descriptor_sha256: payload.descriptorSha256,
      catalog_sha256: payload.catalogSha256,
    },
    file_count: files.length,
    total_bytes: files.reduce((total, item) => total + item.size, 0),
    files,
  };
  const target = resolve(root, output);
  inside(root, target, "Candidate publication manifest");
  await mkdir(dirname(target), { recursive: true });
  await writeFile(target, `${JSON.stringify(manifest, null, 2)}\n`, { flag: "wx", mode: 0o600 });
  return manifest;
}

function validateManifestShape(manifest) {
  exactKeys(manifest, ["schema", "candidate_id", "created_at", "source_sha", "workflow_run_id", "public_origin",
    "release", "file_count", "total_bytes", "files"], "Candidate publication manifest");
  exactKeys(manifest.release, ["version", "channel", "descriptor_sha256", "catalog_sha256"], "Candidate release identity");
  assert.equal(manifest.schema, "oc.desktop-publication-candidate/1", "Unknown candidate publication schema.");
  assert.equal(manifest.candidate_id, candidateIdentity(manifest.release.version, manifest.source_sha, manifest.workflow_run_id),
    "Candidate publication ID differs from its source identity.");
  assert(Number.isFinite(Date.parse(manifest.created_at)), "Candidate publication has no valid creation time.");
  canonicalCandidateOrigin(manifest.public_origin);
  assert.equal(manifest.release.channel, "release-candidate", "Candidate publication channel changed.");
  assert(/^[a-f0-9]{64}$/.test(manifest.release.descriptor_sha256), "Candidate descriptor digest is invalid.");
  assert(/^[a-f0-9]{64}$/.test(manifest.release.catalog_sha256), "Candidate catalog digest is invalid.");
  assert(Array.isArray(manifest.files) && manifest.files.length > 0, "Candidate publication file list is empty.");
  for (const item of manifest.files) {
    exactKeys(item, ["path", "size", "sha256"], "Candidate publication file");
    const segments = typeof item.path === "string" ? item.path.split("/") : [];
    assert(segments.length > 1 && segments.every((segment) => segment && segment !== "." && segment !== ".."
      && /^[A-Za-z0-9._-]+$/.test(segment)),
      "Candidate publication contains an unsafe path.");
    assert(Number.isSafeInteger(item.size) && item.size > 0, `Candidate publication has an invalid size: ${item.path}`);
    assert(/^[a-f0-9]{64}$/.test(item.sha256), `Candidate publication has an invalid digest: ${item.path}`);
  }
}

export async function verifyPublicationCandidate({ candidateRoot, expectedSourceSha, expectedRunId,
  expectedVersion, expectedPublicOrigin }) {
  const root = await realpath(resolve(candidateRoot));
  const manifestPath = resolve(root, manifestRelative);
  const details = await lstat(manifestPath);
  assert(details.isFile() && !details.isSymbolicLink() && details.nlink === 1, "Candidate publication manifest is not an owned regular file.");
  const manifest = JSON.parse(await readFile(manifestPath, "utf8"));
  validateManifestShape(manifest);
  assert.equal(manifest.source_sha, expectedSourceSha, "Candidate source SHA differs from the requested staging source.");
  assert.equal(manifest.workflow_run_id, String(expectedRunId), "Candidate workflow run differs from the requested staging run.");
  assert.equal(manifest.release.version, expectedVersion, "Candidate version differs from the requested staging version.");
  assert.equal(manifest.public_origin, canonicalCandidateOrigin(expectedPublicOrigin), "Candidate origin differs from the staging origin.");
  const current = await controlledFiles(root);
  assert.deepEqual(current.files, manifest.files, "Candidate publication bytes differ from the sealed manifest.");
  assert.equal(manifest.file_count, current.files.length, "Candidate publication file count differs.");
  assert.equal(manifest.total_bytes, current.files.reduce((total, item) => total + item.size, 0), "Candidate publication byte count differs.");
  const payload = await validateCandidatePayload(root, current.files);
  assert.equal(payload.descriptorSha256, manifest.release.descriptor_sha256, "Candidate descriptor digest differs from the manifest.");
  assert.equal(payload.catalogSha256, manifest.release.catalog_sha256, "Candidate catalog digest differs from the manifest.");
  return manifest;
}

export async function publicationDistChecksums(expectations) {
  const manifest = await verifyPublicationCandidate(expectations);
  const entries = manifest.files.filter((item) => item.path.startsWith("dist/"));
  assert(entries.length > 0, "Candidate publication contains no website distribution files.");
  return `${entries.map((item) => `${item.sha256}  ${item.path.slice("dist/".length)}`).join("\n")}\n`;
}

function verificationInputs() {
  return {
    candidateRoot: process.env.OC_DESKTOP_CANDIDATE_ROOT,
    expectedSourceSha: process.env.OC_DESKTOP_CANDIDATE_SOURCE_SHA,
    expectedRunId: process.env.OC_DESKTOP_CANDIDATE_RUN_ID,
    expectedVersion: process.env.OC_DESKTOP_CANDIDATE_VERSION,
    expectedPublicOrigin: process.env.OC_DESKTOP_CANDIDATE_PUBLIC_ORIGIN,
  };
}

async function run() {
  const mode = process.argv[2];
  assert(["seal", "verify", "dist-checksums"].includes(mode) && process.argv.length === 3,
    "Usage: node scripts/release-candidate-publication.mjs seal|verify|dist-checksums");
  if (mode === "seal") {
    assert.equal(process.env.OC_DESKTOP_SEAL_RELEASE_CANDIDATE, "1",
      "Set OC_DESKTOP_SEAL_RELEASE_CANDIDATE=1 only in the candidate assembly job.");
    const coordinates = sealCoordinates();
    const manifest = await sealPublicationCandidate({
      sourceSha: coordinates.sourceSha,
      runId: coordinates.runId,
      publicOrigin: process.env.OC_DESKTOP_CANDIDATE_PUBLIC_ORIGIN,
    });
    console.log(`Sealed publication candidate ${manifest.candidate_id} with ${manifest.file_count} files by ${coordinates.authority}.`);
    return;
  }
  if (mode === "dist-checksums") {
    process.stdout.write(await publicationDistChecksums(verificationInputs()));
    return;
  }
  const manifest = await verifyPublicationCandidate(verificationInputs());
  console.log(`Verified publication candidate ${manifest.candidate_id} without rebuilding source.`);
}

if (process.argv[1] && pathToFileURL(resolve(process.argv[1])).href === import.meta.url) {
  run().catch((error) => {
    console.error(`FAIL: publication candidate: ${error.message}`);
    process.exitCode = 1;
  });
}

export { manifestRelative, sealCoordinates };
