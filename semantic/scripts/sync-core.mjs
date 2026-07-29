#!/usr/bin/env node
import { mkdir, readFile, writeFile } from "node:fs/promises";
import { dirname, resolve } from "node:path";

import { IMPORT_PATH, LOCK_PATH, canonical, pretty, sha256 } from "./lib.mjs";

const source = resolve(process.argv[2] ?? "../one-creator/docs/handbook/.gen/cockpit-core.v1.json");
const document = JSON.parse(await readFile(source, "utf8"));
if (document.schema_version !== 1 || document.package !== "one-creator-core" || !Array.isArray(document.cards)) {
  throw new Error("invalid one-creator semantic package");
}
const actual = sha256(document.cards);
if (actual !== document.content_sha256) throw new Error(`core content hash mismatch: ${actual}`);

const lock = {
  schema_version: 1,
  source_repo: document.source_repo,
  source_revision: document.source_revision,
  content_sha256: document.content_sha256,
};
await mkdir(dirname(IMPORT_PATH), { recursive: true });
await writeFile(IMPORT_PATH, pretty(document), "utf8");
await writeFile(LOCK_PATH, pretty(lock), "utf8");
console.log(`PASS synced core semantic package ${document.cards.length} cards ${actual.slice(0, 12)}`);
