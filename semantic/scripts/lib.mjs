import { createHash } from "node:crypto";
import { readFile, readdir } from "node:fs/promises";
import { dirname, isAbsolute, join, relative, resolve } from "node:path";
import { fileURLToPath } from "node:url";

export const SEMANTIC_ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "..");
export const REPO_ROOT = resolve(SEMANTIC_ROOT, "..");
export const IMPORT_PATH = join(SEMANTIC_ROOT, "imports", "one-creator-core.v1.json");
export const LOCK_PATH = join(SEMANTIC_ROOT, "semantic.lock.json");
export const CARDS_ROOT = join(SEMANTIC_ROOT, "cards");
export const GEN_ROOT = join(SEMANTIC_ROOT, ".gen");

const KINDS = new Set(["concept", "surface", "action", "trace"]);
const DOMAINS = new Set(["goal", "project", "task", "team", "infra", "cockpit", "memory", "system"]);
const IMPLEMENTATION = new Set(["designed", "implemented", "verified", "deprecated", "unknown"]);
const DEPLOYMENT = new Set(["not_deployed", "partial", "deployed", "unknown"]);
const AUDIENCES = new Set(["founder", "partner"]);
const EXPOSURES = new Set(["public", "scoped", "private"]);
const ID_RE = /^(concept|surface|action|trace)\.[a-z0-9][a-z0-9._-]*$/;

export function stable(value) {
  if (Array.isArray(value)) return value.map(stable);
  if (value && typeof value === "object") {
    return Object.fromEntries(Object.keys(value).sort().map((key) => [key, stable(value[key])]));
  }
  return value;
}

export function canonical(value) {
  return JSON.stringify(stable(value));
}

export function sha256(value) {
  return createHash("sha256").update(typeof value === "string" ? value : canonical(value), "utf8").digest("hex");
}

export function pretty(value) {
  return `${JSON.stringify(stable(value), null, 2)}\n`;
}

export async function readJson(path) {
  return JSON.parse(await readFile(path, "utf8"));
}

async function jsonFiles(root) {
  const output = [];
  async function walk(dir) {
    for (const entry of await readdir(dir, { withFileTypes: true })) {
      const path = join(dir, entry.name);
      if (entry.isDirectory()) await walk(path);
      else if (entry.isFile() && entry.name.endsWith(".json")) output.push(path);
    }
  }
  await walk(root);
  return output.sort();
}

function stringList(value, field, { nonempty = false } = {}) {
  const errors = [];
  if (!Array.isArray(value) || value.some((item) => typeof item !== "string" || !item.trim())) {
    return [`${field} must be a list of non-empty strings`];
  }
  if (nonempty && value.length === 0) errors.push(`${field} must not be empty`);
  if (new Set(value).size !== value.length) errors.push(`${field} must not contain duplicates`);
  return errors;
}

export function validateCard(card, source) {
  const errors = [];
  const required = [
    "schema_version", "id", "kind", "title", "summary", "domain", "implementation_status",
    "deployment_status", "audiences", "exposure", "source_refs", "last_reconciled",
  ];
  for (const field of required) if (!(field in card)) errors.push(`missing ${field}`);
  if (card.schema_version !== 1) errors.push("schema_version must equal 1");
  if (typeof card.id !== "string" || !ID_RE.test(card.id)) errors.push("invalid id");
  if (!KINDS.has(card.kind) || !card.id?.startsWith(`${card.kind}.`)) errors.push("kind/id mismatch");
  if (!DOMAINS.has(card.domain)) errors.push("invalid domain");
  if (!IMPLEMENTATION.has(card.implementation_status)) errors.push("invalid implementation_status");
  if (!DEPLOYMENT.has(card.deployment_status)) errors.push("invalid deployment_status");
  if (!EXPOSURES.has(card.exposure)) errors.push("invalid exposure");
  if (typeof card.title !== "string" || !card.title.trim()) errors.push("title must not be empty");
  if (typeof card.summary !== "string" || !card.summary.trim()) errors.push("summary must not be empty");
  if (Buffer.byteLength(card.summary ?? "", "utf8") > 500) errors.push("summary exceeds 500 bytes");
  errors.push(...stringList(card.audiences, "audiences", { nonempty: true }));
  errors.push(...stringList(card.source_refs, "source_refs", { nonempty: true }));
  if (Array.isArray(card.audiences)) {
    if (card.audiences.some((item) => !AUDIENCES.has(item))) errors.push("unknown audience");
    if (card.exposure === "private" && card.audiences.includes("partner")) errors.push("private card leaks to partner");
  }
  if (!/^\d{4}-\d{2}-\d{2}$/.test(card.last_reconciled ?? "")) errors.push("invalid last_reconciled");
  if (source.endsWith(".json") && source.split(/[\\/]/).at(-1) !== `${card.id}.json`) {
    errors.push(`filename must be ${card.id}.json`);
  }
  if (Buffer.byteLength(canonical(card), "utf8") > 12 * 1024) errors.push("card exceeds 12 KiB");
  return errors.map((error) => `${relative(REPO_ROOT, source)}: ${error}`);
}

export async function loadLocalCards() {
  const cards = [];
  const errors = [];
  for (const path of await jsonFiles(CARDS_ROOT)) {
    let card;
    try {
      card = await readJson(path);
    } catch (error) {
      errors.push(`${relative(REPO_ROOT, path)}: ${error instanceof Error ? error.message : String(error)}`);
      continue;
    }
    errors.push(...validateCard(card, path));
    for (const ref of card.source_refs ?? []) {
      const absolute = resolve(REPO_ROOT, ref);
      const within = relative(REPO_ROOT, absolute);
      if (within.startsWith("..") || isAbsolute(within)) errors.push(`${card.id}: source_ref escapes repo`);
      else {
        try {
          await readFile(absolute);
        } catch {
          errors.push(`${card.id}: source_ref does not exist: ${ref}`);
        }
      }
    }
    cards.push(card);
  }
  return { cards: cards.sort((a, b) => a.id.localeCompare(b.id)), errors };
}

export function validateRelations(cards) {
  const ids = new Set(cards.map((card) => card.id));
  const errors = [];
  for (const card of cards) {
    const groups = [
      ...Object.values(card.relations ?? {}),
      card.objects ?? [],
      card.actions ?? [],
    ];
    for (const refs of groups) {
      if (!Array.isArray(refs)) continue;
      for (const ref of refs) if (!ids.has(ref)) errors.push(`${card.id}: missing relation target ${ref}`);
    }
  }
  return errors;
}
