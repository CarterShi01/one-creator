import { cp, mkdtemp, mkdir, readFile, rename, rm, symlink, writeFile } from "node:fs/promises";
import { createHash } from "node:crypto";
import { tmpdir } from "node:os";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";

const root = resolve(fileURLToPath(new URL("..", import.meta.url)));
const dist = resolve(root, "dist");
const rehearsal = await mkdtemp(resolve(tmpdir(), "oc-next-release-rehearsal-"));
const releases = resolve(rehearsal, "releases");
const previous = resolve(releases, "known-good");
const candidate = resolve(releases, "candidate");
const sha = (bytes) => createHash("sha256").update(bytes).digest("hex");
const atomicPoint = async (name) => {
  const next = resolve(rehearsal, "current.next");
  await rm(next, { force: true });
  await symlink(`releases/${name}`, next);
  await rename(next, resolve(rehearsal, "current"));
};

try {
  await mkdir(previous, { recursive: true });
  await writeFile(resolve(previous, "index.html"), "<!doctype html><title>known-good</title>\n");
  await cp(dist, candidate, { recursive: true });
  await atomicPoint("known-good");
  const previousHash = sha(await readFile(resolve(rehearsal, "current/index.html")));
  await atomicPoint("candidate");
  const sourceHash = sha(await readFile(resolve(dist, "index.html")));
  const publishedHash = sha(await readFile(resolve(rehearsal, "current/index.html")));
  if (sourceHash !== publishedHash) throw new Error("candidate artifact changed during atomic activation");

  // A failed smoke is deliberately represented outside the artifact. Static
  // rollback must only repoint the release; no data migration is involved.
  const simulatedSmoke = { ok: false, reason: "injected post-switch P0" };
  if (!simulatedSmoke.ok) await atomicPoint("known-good");
  const rollbackHash = sha(await readFile(resolve(rehearsal, "current/index.html")));
  if (rollbackHash !== previousHash) throw new Error("known-good artifact was not restored");

  const receipt = {
    schema_version: 1,
    rehearsed_at: new Date().toISOString(),
    strategy: "immutable release directories + atomic relative symlink",
    candidate_index_sha256: sourceHash,
    candidate_activation: "passed",
    injected_failure: simulatedSmoke.reason,
    rollback: "passed",
    database_rollback_required: false,
  };
  await writeFile(resolve(root, "migration/m12-rollback-rehearsal.json"), `${JSON.stringify(receipt, null, 2)}\n`);
  process.stdout.write(`✓ release rehearsal: candidate ${sourceHash.slice(0, 12)} activated, failure injected, known-good restored\n`);
} finally {
  await rm(rehearsal, { recursive: true, force: true });
}
