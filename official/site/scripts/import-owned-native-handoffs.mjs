import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { constants, createReadStream } from "node:fs";
import { copyFile, lstat, mkdir, readFile, readdir, realpath, writeFile } from "node:fs/promises";
import { dirname, isAbsolute, join, resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { artifactDefinitions } from "./assemble-release-candidate.mjs";

function exactKeys(value, keys, label) {
  assert.deepEqual(Object.keys(value).sort(), [...keys].sort(), `${label} contains unexpected or missing fields.`);
}

async function digest(file) {
  const hash = createHash("sha256");
  for await (const chunk of createReadStream(file)) hash.update(chunk);
  return hash.digest("hex");
}

async function regularFile(file, label) {
  const details = await lstat(file);
  assert(details.isFile() && !details.isSymbolicLink() && details.nlink === 1,
    `${label} must be one owned regular file.`);
  return details;
}

async function boundedJson(file, label) {
  const details = await regularFile(file, label);
  assert(details.size > 0 && details.size <= 1024 * 1024, `${label} has an unsafe size.`);
  return JSON.parse(await readFile(file, "utf8"));
}

function handoffShape(handoff, sourceSha, version) {
  exactKeys(handoff, ["schema", "created_at", "source_sha", "source_ref", "build_authority", "version",
    "target", "artifact", "evidence"], "Owned native handoff");
  exactKeys(handoff.artifact, ["filename", "size", "sha256"], "Owned native artifact");
  assert.equal(handoff.schema, "oc.desktop-owned-native-handoff/1");
  assert(Number.isFinite(Date.parse(handoff.created_at)), "Owned native handoff has no valid creation time.");
  assert.equal(handoff.source_sha, sourceSha, "Owned native handoff source SHA differs.");
  assert.equal(handoff.source_ref, "refs/heads/master");
  assert.equal(handoff.build_authority, "operator-owned");
  assert.equal(handoff.version, version, "Owned native handoff version differs.");
  assert(Number.isSafeInteger(handoff.artifact.size) && handoff.artifact.size > 0);
  assert(/^[a-f0-9]{64}$/.test(handoff.artifact.sha256));
  assert.deepEqual(handoff.evidence, ["native-verification.json"]);
  return handoff;
}

async function verifyBundle(directory, definition, sourceSha, version) {
  const directoryDetails = await lstat(directory);
  assert(directoryDetails.isDirectory() && !directoryDetails.isSymbolicLink(),
    `Owned ${definition.platform}:${definition.arch} bundle must be an owned directory.`);
  const root = await realpath(directory);
  const entries = (await readdir(root)).sort();
  const expected = [definition.filename, "handoff.json", "native-verification.json"].sort();
  assert.deepEqual(entries, expected, `Owned ${definition.platform}:${definition.arch} bundle contains unexpected files.`);
  const handoff = handoffShape(await boundedJson(join(root, "handoff.json"), "Owned native handoff"), sourceSha, version);
  const target = `${definition.platform}:${definition.arch}`;
  assert.equal(handoff.target, target);
  assert.equal(handoff.artifact.filename, definition.filename);
  const artifactPath = join(root, definition.filename);
  const artifact = await regularFile(artifactPath, "Owned native artifact");
  assert.equal(artifact.size, handoff.artifact.size, "Owned native artifact size differs.");
  assert.equal(await digest(artifactPath), handoff.artifact.sha256, "Owned native artifact digest differs.");

  const native = await boundedJson(join(root, "native-verification.json"), "Native verification receipt");
  exactKeys(native, ["schema", "verified_at", "version", "target", "filename", "size", "sha256",
    "release_trust", "security"], "Native verification receipt");
  assert.equal(native.schema, "oc.desktop-release-artifact/1");
  assert.equal(native.version, version);
  assert.equal(native.target, target);
  assert.equal(native.filename, definition.filename);
  assert.equal(native.size, handoff.artifact.size);
  assert.equal(native.sha256, handoff.artifact.sha256);
  // The OC center ships inside the application; there is no separate release to verify.
  assert.equal(native.release_trust, "bundled-native-runtime");
  assert(Number.isFinite(Date.parse(native.verified_at)), "Native verification receipt has no valid time.");
  if (definition.platform === "windows") {
    exactKeys(native.security, ["installer_authenticode", "installed_executable_authenticode", "mark_of_the_web"],
      "Windows security receipt");
    for (const value of [native.security.installer_authenticode, native.security.installed_executable_authenticode]) {
      exactKeys(value, ["status", "subject", "thumbprint"], "Authenticode identity");
      assert.equal(value.status, "Valid");
      assert(typeof value.subject === "string" && value.subject.length > 0);
      assert(typeof value.thumbprint === "string" && /^[A-F0-9]{40}$/i.test(value.thumbprint));
    }
    assert.equal(native.security.installed_executable_authenticode.subject,
      native.security.installer_authenticode.subject,
    "Windows installer and installed executable must have the same Authenticode subject.");
    assert.equal(native.security.installed_executable_authenticode.thumbprint.toUpperCase(),
      native.security.installer_authenticode.thumbprint.toUpperCase(),
    "Windows installer and installed executable must have the same Authenticode thumbprint.");
  } else {
    exactKeys(native.security, ["artifact_quarantine", "installed_app_quarantine", "authorities", "codesign",
      "gatekeeper", "notarization_ticket"], "macOS security receipt");
    assert.equal(native.security.codesign, true);
    assert.equal(native.security.gatekeeper, true);
    assert.equal(native.security.notarization_ticket, true);
    assert(Array.isArray(native.security.authorities)
      && native.security.authorities.some((value) => value.startsWith("Developer ID Application:")),
    "macOS security receipt has no Developer ID Application authority.");
  }

  return { root, artifactPath, handoff, native };
}

export async function importOwnedNativeHandoffs({ handoffRoot, destination, receipt, sourceSha, version,
  scope = "windows-first" }) {
  assert(/^[a-f0-9]{40}$/.test(sourceSha), "Owned native import requires an exact lowercase source SHA.");
  assert(typeof version === "string" && version.length > 0, "Owned native import requires a version.");
  for (const [label, value] of [["handoff root", handoffRoot], ["destination", destination], ["receipt", receipt]]) {
    assert(isAbsolute(value), `Owned native ${label} must be an absolute path.`);
  }
  const root = await realpath(handoffRoot);
  assert.equal(root, resolve(handoffRoot), "Owned native handoff root must be canonical.");
  const definitions = artifactDefinitions(version, scope);
  assert.deepEqual((await readdir(root)).sort(), definitions.map((value) => `${value.platform}-${value.arch}`).sort(),
    `Owned native handoff root must contain exactly the ${scope} platform bundles.`);
  const bundles = [];
  for (const definition of definitions) {
    bundles.push(await verifyBundle(join(root, `${definition.platform}-${definition.arch}`), definition, sourceSha, version));
  }
  const output = resolve(destination);
  const receiptPath = resolve(receipt);
  assert.equal(await realpath(dirname(output)), dirname(output), "Owned native import parent must be canonical.");
  assert.equal(await realpath(dirname(receiptPath)), dirname(receiptPath), "Owned native receipt parent must be canonical.");
  await assert.rejects(lstat(output), (error) => error?.code === "ENOENT",
    "Owned native import destination must not exist.");
  await assert.rejects(lstat(receiptPath), (error) => error?.code === "ENOENT",
    "Owned native import receipt must not exist.");
  await mkdir(output, { mode: 0o700 });
  for (const bundle of bundles) {
    const target = join(output, bundle.handoff.artifact.filename);
    await copyFile(bundle.artifactPath, target, constants.COPYFILE_EXCL);
    const copied = await regularFile(target, "Imported native artifact");
    assert.equal(copied.size, bundle.handoff.artifact.size, "Imported native artifact size changed during copy.");
    assert.equal(await digest(target), bundle.handoff.artifact.sha256,
      "Imported native artifact changed during copy.");
  }
  const document = {
    schema: "oc.desktop-owned-native-import/2",
    imported_at: new Date().toISOString(),
    source_sha: sourceSha,
    source_ref: "refs/heads/master",
    build_authority: "operator-owned",
    version,
    scope,
    artifacts: bundles.map(({ handoff }) => ({ target: handoff.target, ...handoff.artifact })),
  };
  await writeFile(receiptPath, `${JSON.stringify(document, null, 2)}\n`, { flag: "wx", mode: 0o600 });
  console.log(`Imported ${bundles.length} operator-owned native artifacts into ${output}.`);
  return document;
}

function environment() {
  return {
    handoffRoot: process.env.OC_DESKTOP_OWNED_HANDOFF_ROOT,
    destination: process.env.OC_DESKTOP_OWNED_ARTIFACT_DIR,
    receipt: process.env.OC_DESKTOP_OWNED_IMPORT_RECEIPT,
    sourceSha: process.env.OC_DESKTOP_SOURCE_SHA,
    version: process.env.OC_CANDIDATE_VERSION,
    scope: process.env.OC_DESKTOP_CANDIDATE_SCOPE || "windows-first",
  };
}

if (process.argv[1] && pathToFileURL(resolve(process.argv[1])).href === import.meta.url) {
  importOwnedNativeHandoffs(environment()).catch((error) => {
    console.error(`FAIL: import operator-owned native handoffs: ${error.message}`);
    process.exitCode = 1;
  });
}

export { handoffShape };
