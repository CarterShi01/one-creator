#!/usr/bin/env node
import { mkdir, readFile, writeFile } from "node:fs/promises";
import { join } from "node:path";

import {
  GEN_ROOT,
  IMPORT_PATH,
  LOCK_PATH,
  canonical,
  loadLocalCards,
  pretty,
  readJson,
  sha256,
  validateCard,
  validateRelations,
} from "./lib.mjs";

const check = process.argv.includes("--check");
const core = await readJson(IMPORT_PATH);
const lock = await readJson(LOCK_PATH);
if (core.content_sha256 !== lock.content_sha256 || core.source_revision !== lock.source_revision) {
  throw new Error("semantic.lock.json does not match imported core package");
}
if (sha256(core.cards) !== core.content_sha256) throw new Error("imported core package content hash mismatch");
const { cards: localCards, errors } = await loadLocalCards();
for (const card of core.cards) errors.push(...validateCard(card, `${card.id}.yaml`));

const cards = [
  ...core.cards.map((card) => ({ ...card, source_repo: "one-creator" })),
  ...localCards.map((card) => ({ ...card, source_repo: "oc-cockpit" })),
].sort((a, b) => a.id.localeCompare(b.id));
const duplicates = cards.filter((card, index) => cards.findIndex((item) => item.id === card.id) !== index);
if (duplicates.length) errors.push(`duplicate ids: ${duplicates.map((card) => card.id).join(", ")}`);
errors.push(...validateRelations(cards));
if (errors.length) throw new Error(errors.join("\n"));

function projectCards(audience) {
  const visible = cards.filter((card) => card.audiences.includes(audience)
    && (audience !== "partner" || card.exposure !== "private"));
  const visibleIds = new Set(visible.map((card) => card.id));
  return visible.map((card) => {
    const projected = { ...card };
    for (const field of ["objects", "actions"]) {
      if (Array.isArray(projected[field])) {
        projected[field] = projected[field].filter((ref) => visibleIds.has(ref));
      }
    }
    if (projected.relations && typeof projected.relations === "object") {
      projected.relations = Object.fromEntries(
        Object.entries(projected.relations)
          .map(([name, refs]) => [name, refs.filter((ref) => visibleIds.has(ref))])
          .filter(([, refs]) => refs.length > 0),
      );
    }
    return projected;
  });
}

function runtimeDocument(audience, projectedCards) {
  return {
    schema_version: 1,
    package: "oc-cockpit-runtime",
    audience,
    core_revision: lock.source_revision,
    core_sha256: lock.content_sha256,
    content_sha256: sha256(projectedCards),
    cards: projectedCards,
  };
}

const documents = {
  "runtime-catalog.v1.json": runtimeDocument("all", cards),
  "founder.v1.json": runtimeDocument("founder", projectCards("founder")),
  "partner.v1.json": runtimeDocument("partner", projectCards("partner")),
};
for (const [name, document] of Object.entries(documents)) {
  const projectionErrors = validateRelations(document.cards);
  if (projectionErrors.length) throw new Error(`${name} has dangling refs:\n${projectionErrors.join("\n")}`);
}

const drift = [];
for (const [name, document] of Object.entries(documents)) {
  const path = join(GEN_ROOT, name);
  const expected = pretty(document);
  let actual = "";
  try {
    actual = (await readFile(path, "utf8")).replaceAll("\r\n", "\n");
  } catch {
    // Missing output is drift.
  }
  if (actual !== expected) drift.push(path);
}
if (check) {
  if (drift.length) throw new Error(`generated semantic drift:\n${drift.join("\n")}`);
  console.log(`PASS runtime semantic catalog checked ${cards.length} cards`);
} else {
  await mkdir(GEN_ROOT, { recursive: true });
  for (const [name, document] of Object.entries(documents)) {
    await writeFile(join(GEN_ROOT, name), pretty(document), "utf8");
  }
  console.log(`PASS runtime semantic catalog built ${cards.length} cards`);
}
