import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { createReadStream } from "node:fs";
import { lstat, readFile, readdir, realpath, stat, writeFile } from "node:fs/promises";
import { basename, dirname, join, resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { validateReleaseDescriptor } from "../src/release-contract.js";

const website = fileURLToPath(new URL("../", import.meta.url));
const repository = resolve(website, "..", "..");
const sourcePackage = JSON.parse(await readFile(resolve(repository, "frontend", "client", "host", "package.json"), "utf8"));

export function publicOrigin(value) {
  const parsed = new URL(value);
  assert.equal(parsed.protocol, "https:", "Candidate public origin must use HTTPS.");
  assert.equal(parsed.username, "", "Candidate public origin cannot contain credentials.");
  assert.equal(parsed.password, "", "Candidate public origin cannot contain credentials.");
  assert.equal(parsed.pathname, "/", "Candidate public origin must be an origin.");
  assert.equal(parsed.search, "", "Candidate public origin cannot contain a query.");
  assert.equal(parsed.hash, "", "Candidate public origin cannot contain a fragment.");
  assert.equal(value, `${parsed.origin}/`, "Candidate public origin must use canonical origin form ending in /.");
  return value;
}

function artifactDefinitions(version, scope = "windows-first") {
  const all = [
    { platform: "windows", arch: "x64", filename: `OC-${version}-win-x64.exe`,
      contentType: "application/vnd.microsoft.portable-executable", signing: "authenticode" },
    { platform: "macos", arch: "arm64", filename: `OC-${version}-mac-arm64.zip`,
      contentType: "application/zip", signing: "developer-id-notarized" },
    { platform: "macos", arch: "x64", filename: `OC-${version}-mac-x64.zip`,
      contentType: "application/zip", signing: "developer-id-notarized" },
  ];
  assert(["windows-first", "all-desktop"].includes(scope), "Unknown desktop release scope.");
  return scope === "windows-first" ? all.slice(0, 1) : all;
}

async function digest(file) {
  const hash = createHash("sha256");
  for await (const chunk of createReadStream(file)) hash.update(chunk);
  return hash.digest("hex");
}

export async function assembleReleaseCandidate({ version, sourceVersion, artifactDirectory, releaseNotes,
  scope = "windows-first" }) {
  assert.equal(version, sourceVersion, `Candidate ${version} differs from desktop source ${sourceVersion}.`);
  assert(Array.isArray(releaseNotes) && releaseNotes.length > 0 && releaseNotes.length <= 20,
    "Supply between one and twenty release notes.");
  const notes = releaseNotes.map((note) => {
    assert.equal(typeof note, "string", "Release notes must be strings.");
    const value = note.trim();
    assert(value && value.length <= 500, "Each release note must contain 1-500 characters.");
    return value;
  });
  const root = await realpath(resolve(artifactDirectory));
  const definitions = artifactDefinitions(version, scope);
  assert.deepEqual((await readdir(root)).sort(), definitions.map((value) => value.filename).sort(),
    `Candidate artifact directory must contain exactly the approved ${scope} native files.`);
  const artifacts = [];
  for (const definition of definitions) {
    const file = join(root, definition.filename);
    const details = await lstat(file);
    assert(details.isFile() && !details.isSymbolicLink(), `Candidate artifact is not a regular file: ${definition.filename}`);
    assert.equal(await realpath(file), file, `Candidate artifact escaped its directory: ${definition.filename}`);
    assert(details.size > 0, `Candidate artifact is empty: ${definition.filename}`);
    artifacts.push({ ...definition, size: details.size, sha256: await digest(file) });
    const after = await stat(file);
    assert.equal(after.size, details.size, `Candidate artifact changed while hashing: ${definition.filename}`);
    assert.equal(after.mtimeMs, details.mtimeMs, `Candidate artifact timestamp changed while hashing: ${definition.filename}`);
  }
  return validateReleaseDescriptor({
    schemaVersion: 2,
    product: "OC",
    scope,
    version,
    channel: "release-candidate",
    label: "RELEASE CANDIDATE",
    releaseNotes: notes,
    artifacts,
  });
}

export async function writeCandidateDescriptor(descriptor, destination, { replacePreview = false } = {}) {
  validateReleaseDescriptor(descriptor);
  const target = resolve(destination);
  if (replacePreview) {
    const current = validateReleaseDescriptor(JSON.parse(await readFile(target, "utf8")));
    assert.equal(current.channel, "dev-preview", "Only an explicit developer-preview descriptor can be replaced during candidate assembly.");
    await writeFile(target, `${JSON.stringify(descriptor, null, 2)}\n`);
  } else {
    await writeFile(target, `${JSON.stringify(descriptor, null, 2)}\n`, { flag: "wx" });
  }
  return target;
}

function parseArgs(argv) {
  const values = { notes: [] };
  for (let index = 0; index < argv.length; index += 1) {
    const name = argv[index];
    if (name === "--replace-preview") {
      assert(!values.replacePreview, "Duplicate --replace-preview.");
      values.replacePreview = true;
      continue;
    }
    const value = argv[index + 1];
    assert(name?.startsWith("--") && value && !value.startsWith("--"), `Invalid argument near ${name || "end"}.`);
    index += 1;
    if (name === "--release-note") values.notes.push(value);
    else {
      const key = name.slice(2);
      assert(!Object.hasOwn(values, key), `Duplicate argument ${name}.`);
      values[key] = value;
    }
  }
  for (const name of ["version", "artifact-directory", "destination"]) assert(values[name], `Missing --${name}.`);
  assert(values.notes.length > 0, "Supply at least one --release-note.");
  assert.equal(Object.keys(values).filter((key) => !["notes", "replacePreview", "version", "artifact-directory", "destination", "scope"].includes(key)).length,
    0, "Unknown candidate assembly argument.");
  values.scope ??= "windows-first";
  assert(["windows-first", "all-desktop"].includes(values.scope), "Unknown desktop release scope.");
  return values;
}

async function run() {
  assert.equal(process.env.OC_DESKTOP_ASSEMBLE_RELEASE_CANDIDATE, "1",
    "Set OC_DESKTOP_ASSEMBLE_RELEASE_CANDIDATE=1 only in the release-candidate assembly job.");
  publicOrigin(process.env.OC_DESKTOP_CANDIDATE_PUBLIC_ORIGIN);
  const values = process.argv.length > 2 ? parseArgs(process.argv.slice(2)) : {
    version: process.env.OC_DESKTOP_CANDIDATE_VERSION,
    "artifact-directory": process.env.OC_DESKTOP_CANDIDATE_ARTIFACT_DIR,
    destination: resolve(website, "downloads", "release.json"),
    notes: [process.env.OC_DESKTOP_CANDIDATE_RELEASE_NOTE],
    scope: process.env.OC_DESKTOP_CANDIDATE_SCOPE || "windows-first",
    replacePreview: true,
  };
  for (const name of ["version", "artifact-directory"]) assert(values[name], `Missing candidate environment for ${name}.`);
  assert(values.notes.every(Boolean), "Missing candidate release note.");
  const destination = resolve(values.destination);
  assert.equal(destination, resolve(website, "downloads", "release.json"),
    "The release assembly job may replace only official/site/downloads/release.json.");
  const descriptor = await assembleReleaseCandidate({
    version: values.version,
    sourceVersion: sourcePackage.version,
    artifactDirectory: values["artifact-directory"],
    releaseNotes: values.notes,
    scope: values.scope,
  });
  await writeCandidateDescriptor(descriptor, destination, { replacePreview: values.replacePreview === true });
  console.log(`Assembled signed OC ${descriptor.version} release candidate from ${descriptor.artifacts.length} native files.`);
}

if (process.argv[1] && pathToFileURL(resolve(process.argv[1])).href === import.meta.url) {
  run().catch((error) => {
    console.error(`FAIL: assemble desktop release candidate: ${error.message}`);
    process.exitCode = 1;
  });
}

export { artifactDefinitions, parseArgs };
