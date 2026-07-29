import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import type { SemanticAudience, SemanticCard } from "../../../contract/semantic.js";

interface RuntimeCatalogDocument {
  schema_version: 1;
  package: "oc-cockpit-runtime";
  audience: string;
  core_revision: string;
  core_sha256: string;
  content_sha256: string;
  cards: SemanticCard[];
}

export interface SemanticCatalog {
  revision: string;
  cards: readonly SemanticCard[];
  byId: ReadonlyMap<string, SemanticCard>;
}

const cache = new Map<SemanticAudience, SemanticCatalog>();

function stable(value: unknown): unknown {
  if (Array.isArray(value)) return value.map(stable);
  if (value != null && typeof value === "object") {
    return Object.fromEntries(Object.entries(value as Record<string, unknown>)
      .sort(([left], [right]) => left.localeCompare(right))
      .map(([key, item]) => [key, stable(item)]));
  }
  return value;
}

function contentHash(cards: SemanticCard[]): string {
  return createHash("sha256").update(JSON.stringify(stable(cards)), "utf8").digest("hex");
}

function candidates(audience: SemanticAudience): string[] {
  const filename = `${audience}.v1.json`;
  const configured = process.env.OC_SEMANTIC_CATALOG_DIR?.trim();
  return [
    ...(configured ? [resolve(configured, filename)] : []),
    resolve(process.cwd(), "semantic", ".gen", filename),
    resolve(process.cwd(), "..", "semantic", ".gen", filename),
  ];
}

function parse(path: string, audience: SemanticAudience): SemanticCatalog {
  const document = JSON.parse(readFileSync(path, "utf8")) as RuntimeCatalogDocument;
  if (document.schema_version !== 1 || document.package !== "oc-cockpit-runtime") {
    throw new Error(`语义目录契约不兼容:${path}`);
  }
  if (document.audience !== audience || !Array.isArray(document.cards)) {
    throw new Error(`语义目录受众不匹配:${path}`);
  }
  if (contentHash(document.cards) !== document.content_sha256) {
    throw new Error(`语义目录内容 hash 不匹配:${path}`);
  }
  const byId = new Map<string, SemanticCard>();
  for (const card of document.cards) {
    if (typeof card.id !== "string" || byId.has(card.id)) throw new Error(`语义卡 ID 非法或重复:${card.id}`);
    if (audience === "partner" && (card.exposure === "private" || !card.audiences.includes("partner"))) {
      throw new Error(`Partner 语义目录含越权卡:${card.id}`);
    }
    byId.set(card.id, card);
  }
  return { revision: document.content_sha256, cards: document.cards, byId };
}

export function loadSemanticCatalog(audience: SemanticAudience): SemanticCatalog {
  const found = cache.get(audience);
  if (found) return found;
  const failures: string[] = [];
  for (const path of candidates(audience)) {
    try {
      const catalog = parse(path, audience);
      cache.set(audience, catalog);
      return catalog;
    } catch (error) {
      failures.push(`${path}:${error instanceof Error ? error.message : String(error)}`);
    }
  }
  throw new Error(`本地语义目录不可用:${failures.join(" | ")}`);
}

export function clearSemanticCatalogCache(): void {
  cache.clear();
}
