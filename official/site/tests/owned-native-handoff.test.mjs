import { test } from "node:test";
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { mkdtemp, mkdir, readFile, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { importOwnedNativeHandoffs } from "../scripts/import-owned-native-handoffs.mjs";
import { artifactDefinitions } from "../scripts/assemble-release-candidate.mjs";

const version = "1.2.3";
const sourceSha = "a".repeat(40);
const signerThumbprint = "A1".repeat(20);
function sha256(value) {
  return createHash("sha256").update(value).digest("hex");
}

async function bundle(root, definition) {
  const target = `${definition.platform}:${definition.arch}`;
  const directory = join(root, `${definition.platform}-${definition.arch}`);
  await mkdir(directory, { recursive: true });
  const bytes = Buffer.from(`signed-${target}`);
  const artifact = { filename: definition.filename, size: bytes.length, sha256: sha256(bytes) };
  await writeFile(join(directory, definition.filename), bytes);
  await writeFile(join(directory, "handoff.json"), JSON.stringify({
    schema: "oc.desktop-owned-native-handoff/1", created_at: "2026-11-09T00:00:00.000Z",
    source_sha: sourceSha, source_ref: "refs/heads/master", build_authority: "operator-owned",
    version, target, artifact,
    evidence: ["native-verification.json"],
  }));
  await writeFile(join(directory, "native-verification.json"), JSON.stringify({
    schema: "oc.desktop-release-artifact/1", verified_at: "2026-11-09T00:00:00.000Z", version,
    target, ...artifact, release_trust: "bundled-native-runtime",
    security: definition.platform === "windows" ? {
      installer_authenticode: { status: "Valid", subject: "CN=Fixture", thumbprint: signerThumbprint },
      installed_executable_authenticode: { status: "Valid", subject: "CN=Fixture", thumbprint: signerThumbprint },
      mark_of_the_web: false,
    } : {
      artifact_quarantine: false, installed_app_quarantine: false,
      authorities: ["Developer ID Application: Fixture"], codesign: true, gatekeeper: true,
      notarization_ticket: true,
    },
  }));
}

async function fixture() {
  const temp = await mkdtemp(join(tmpdir(), "oc-owned-import-test-"));
  const handoffs = join(temp, "handoffs");
  await mkdir(handoffs);
  for (const definition of artifactDefinitions(version)) await bundle(handoffs, definition);
  return { temp, handoffs, artifacts: join(temp, "artifacts"), receipt: join(temp, "receipt.json") };
}

test("Linux publisher imports exactly the Windows-first operator-owned native handoff", async () => {
  const paths = await fixture();
  try {
    const receipt = await importOwnedNativeHandoffs({ handoffRoot: paths.handoffs,
      destination: paths.artifacts, receipt: paths.receipt, sourceSha, version });
    assert.equal(receipt.scope, "windows-first");
    assert.equal(receipt.artifacts.length, 1);
    assert.deepEqual(receipt.artifacts.map((item) => item.target), ["windows:x64"]);
    assert.equal(JSON.parse(await readFile(paths.receipt, "utf8")).source_sha, sourceSha);
    await assert.rejects(importOwnedNativeHandoffs({ handoffRoot: paths.handoffs,
      destination: paths.artifacts, receipt: paths.receipt, sourceSha, version }), /must not exist/);
  } finally { await rm(paths.temp, { recursive: true }); }
});

test("Linux publisher rejects native bytes changed after handoff export", async () => {
  const paths = await fixture();
  try {
    await writeFile(join(paths.handoffs, "windows-x64", `OC-${version}-win-x64.exe`), "changed-after-export");
    await assert.rejects(importOwnedNativeHandoffs({ handoffRoot: paths.handoffs,
      destination: paths.artifacts, receipt: paths.receipt, sourceSha, version }), /size|digest/);
  } finally { await rm(paths.temp, { recursive: true }); }
});

test("Linux publisher rejects a Windows installer and executable signed by different identities", async () => {
  const paths = await fixture();
  try {
    const receiptPath = join(paths.handoffs, "windows-x64", "native-verification.json");
    const receipt = JSON.parse(await readFile(receiptPath, "utf8"));
    receipt.security.installed_executable_authenticode.thumbprint = "B2".repeat(20);
    await writeFile(receiptPath, JSON.stringify(receipt));
    await assert.rejects(importOwnedNativeHandoffs({ handoffRoot: paths.handoffs,
      destination: paths.artifacts, receipt: paths.receipt, sourceSha, version }), /same Authenticode thumbprint/);
  } finally { await rm(paths.temp, { recursive: true }); }
});
