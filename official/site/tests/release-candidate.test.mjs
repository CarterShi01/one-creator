import assert from "node:assert/strict";
import { mkdtemp, rm, symlink, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import test from "node:test";
import { artifactDefinitions, assembleReleaseCandidate, parseArgs, publicOrigin, writeCandidateDescriptor } from "../scripts/assemble-release-candidate.mjs";

async function fixture(version = "1.2.3") {
  const root = await mkdtemp(join(tmpdir(), "oc-release-candidate-"));
  for (const [index, artifact] of artifactDefinitions(version).entries()) {
    await writeFile(join(root, artifact.filename), `native-${artifact.platform}-${artifact.arch}-${index}`);
  }
  return root;
}

test("candidate assembly defaults to one signed Windows-first native file", async (t) => {
  const root = await fixture();
  t.after(() => rm(root, { recursive: true, force: true }));
  const descriptor = await assembleReleaseCandidate({
    version: "1.2.3", sourceVersion: "1.2.3", artifactDirectory: root,
    releaseNotes: [" Signed native candidate. "],
  });
  assert.equal(descriptor.channel, "release-candidate");
  assert.equal(descriptor.releaseNotes[0], "Signed native candidate.");
  assert.equal(descriptor.scope, "windows-first");
  assert.deepEqual(descriptor.artifacts.map((value) => value.signing), ["authenticode"]);
  assert(descriptor.artifacts.every((value) => value.size > 0 && /^[a-f0-9]{64}$/.test(value.sha256)));

  const destination = join(root, "descriptor.json");
  await writeCandidateDescriptor(descriptor, destination);
  assert.equal(JSON.parse(await (await import("node:fs/promises")).readFile(destination, "utf8")).version, "1.2.3");
  await assert.rejects(() => writeCandidateDescriptor(descriptor, destination), /EEXIST/);
});

test("candidate assembly rejects version splits, missing, extra and linked artifacts", async (t) => {
  const root = await fixture();
  t.after(() => rm(root, { recursive: true, force: true }));
  await assert.rejects(() => assembleReleaseCandidate({
    version: "1.2.3", sourceVersion: "1.2.4", artifactDirectory: root, releaseNotes: ["note"],
  }), /differs/);
  await writeFile(join(root, "unexpected.txt"), "extra");
  await assert.rejects(() => assembleReleaseCandidate({
    version: "1.2.3", sourceVersion: "1.2.3", artifactDirectory: root, releaseNotes: ["note"],
  }), /exactly the approved windows-first/);
  await rm(join(root, "unexpected.txt"));
  const name = artifactDefinitions("1.2.3")[0].filename;
  await rm(join(root, name));
  await symlink("missing-installer.exe", join(root, name));
  await assert.rejects(() => assembleReleaseCandidate({
    version: "1.2.3", sourceVersion: "1.2.3", artifactDirectory: root, releaseNotes: ["note"],
  }), /regular file/);
});

test("candidate assembly CLI is explicit and closed", () => {
  const args = ["--version", "1.2.3", "--artifact-directory", "/candidate", "--destination", "/release.json",
    "--release-note", "one", "--release-note", "two", "--scope", "windows-first", "--replace-preview"];
  const values = parseArgs(args);
  assert.deepEqual(values.notes, ["one", "two"]);
  assert.equal(values.replacePreview, true);
  assert.equal(values.scope, "windows-first");
  assert.throws(() => parseArgs([...args, "--unknown", "x"]), /Unknown/);
  assert.throws(() => parseArgs(args.slice(0, 6)), /release-note/);
  assert.equal(publicOrigin("https://oc.enjoyapier.cloud/"), "https://oc.enjoyapier.cloud/");
  for (const value of ["http://oc.enjoyapier.cloud/", "https://oc.enjoyapier.cloud", "https://oc.enjoyapier.cloud/path",
    "https://user:secret@oc.enjoyapier.cloud/"]) assert.throws(() => publicOrigin(value));
});
