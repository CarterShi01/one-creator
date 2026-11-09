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
const metadata = {
  releaseUrl: "https://oc.enjoyapier.cloud/releases/personal/9.8.7/contextoctopus-personal-9.8.7.tar.gz",
  installerImage: `oc.enjoyapier.cloud/contextoctopus/personal/installer@sha256:${"b".repeat(64)}`,
  installerVersion: "9.8.7",
  officialHome: "https://oc.enjoyapier.cloud/",
};

function sha256(value) {
  return createHash("sha256").update(value).digest("hex");
}

async function bundle(root, definition, changed = {}) {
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
    evidence: ["native-verification.json", "personal-release-inputs.json", "personal-release-verification.json"],
  }));
  await writeFile(join(directory, "native-verification.json"), JSON.stringify({
    schema: "oc.desktop-release-artifact/1", verified_at: "2026-11-09T00:00:00.000Z", version,
    target, ...artifact, release_trust: "embedded-contextoctopus-ed25519-public-key",
    security: definition.platform === "windows" ? {
      installer_authenticode: { status: "Valid", subject: "CN=Fixture", thumbprint: "AA" },
      installed_executable_authenticode: { status: "Valid", subject: "CN=Fixture", thumbprint: "AA" },
      mark_of_the_web: false,
    } : {
      artifact_quarantine: false, installed_app_quarantine: false,
      authorities: ["Developer ID Application: Fixture"], codesign: true, gatekeeper: true,
      notarization_ticket: true,
    },
  }));
  await writeFile(join(directory, "personal-release-inputs.json"), JSON.stringify({
    schema: "oc.desktop-release-inputs/2", target,
    signature_verifier: "embedded-contextoctopus-ed25519-public-key", metadata: { ...metadata, ...changed },
  }));
  await writeFile(join(directory, "personal-release-verification.json"), JSON.stringify({
    schema: "oc.desktop-personal-release-verification/2", manifest_sha256: `sha256:${"c".repeat(64)}`,
    release_id: "9.8.7-cccccccccccc", release_url: changed.releaseUrl || metadata.releaseUrl,
    signature_algorithm: "ed25519", signature_authority: "contextoctopus-official-release-v1",
    signature_key_id: `sha256:${"d".repeat(64)}`, verified_at: "2026-11-09T00:00:00.000Z",
    version: changed.installerVersion || metadata.installerVersion,
  }));
}

async function fixture(changedTarget = null) {
  const temp = await mkdtemp(join(tmpdir(), "oc-owned-import-test-"));
  const handoffs = join(temp, "handoffs");
  await mkdir(handoffs);
  for (const definition of artifactDefinitions(version)) {
    const target = `${definition.platform}:${definition.arch}`;
    await bundle(handoffs, definition, target === changedTarget ? {
      installerVersion: "9.8.8",
      releaseUrl: "https://oc.enjoyapier.cloud/releases/personal/9.8.8/contextoctopus-personal-9.8.8.tar.gz",
    } : {});
  }
  return { temp, handoffs, artifacts: join(temp, "artifacts"), receipt: join(temp, "receipt.json") };
}

test("Linux publisher imports exactly three source-bound operator-owned native handoffs", async () => {
  const paths = await fixture();
  try {
    const receipt = await importOwnedNativeHandoffs({ handoffRoot: paths.handoffs,
      destination: paths.artifacts, receipt: paths.receipt, sourceSha, version });
    assert.equal(receipt.artifacts.length, 3);
    assert.deepEqual(receipt.artifacts.map((item) => item.target).sort(),
      ["macos:arm64", "macos:x64", "windows:x64"]);
    assert.equal(JSON.parse(await readFile(paths.receipt, "utf8")).source_sha, sourceSha);
    await assert.rejects(importOwnedNativeHandoffs({ handoffRoot: paths.handoffs,
      destination: paths.artifacts, receipt: paths.receipt, sourceSha, version }), /must not exist/);
  } finally { await rm(paths.temp, { recursive: true }); }
});

test("Linux publisher rejects native builders that verified different Personal releases", async () => {
  const paths = await fixture("macos:arm64");
  try {
    await assert.rejects(importOwnedNativeHandoffs({ handoffRoot: paths.handoffs,
      destination: paths.artifacts, receipt: paths.receipt, sourceSha, version }), /same Personal release/);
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
