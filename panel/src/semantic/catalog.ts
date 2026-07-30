import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import type {
  SemanticAudience,
  SemanticCard,
} from "../../../contract/semantic.js";
import { semanticCardsForTools } from "../bot/tools/registry.js";

interface CorePackage {
  schema_version: 1;
  package: "one-creator-core";
  source_revision: string;
  content_sha256: string;
  cards: SemanticCard[];
}

interface SurfacePackage {
  schema_version: 1;
  package: "oc-cockpit-surfaces";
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
    return Object.fromEntries(
      Object.entries(value as Record<string, unknown>)
        .sort(([left], [right]) => left.localeCompare(right))
        .map(([key, item]) => [key, stable(item)]),
    );
  }
  return value;
}

function contentHash(cards: readonly SemanticCard[]): string {
  return createHash("sha256")
    .update(JSON.stringify(stable(cards)), "utf8")
    .digest("hex");
}

function roots(): string[] {
  const configured = process.env.OC_SEMANTIC_RESOURCE_DIR?.trim();
  return [
    ...(configured ? [resolve(configured)] : []),
    resolve(process.cwd(), "resources", "semantic"),
    resolve(process.cwd(), "panel", "resources", "semantic"),
    resolve(process.cwd(), "..", "panel", "resources", "semantic"),
  ];
}

function readPackages(root: string): {
  core: CorePackage;
  surfaces: SurfacePackage;
} {
  const core = JSON.parse(
    readFileSync(resolve(root, "core.v1.json"), "utf8"),
  ) as CorePackage;
  const surfaces = JSON.parse(
    readFileSync(resolve(root, "surfaces.json"), "utf8"),
  ) as SurfacePackage;
  if (
    core.schema_version !== 1 ||
    core.package !== "one-creator-core" ||
    !Array.isArray(core.cards)
  ) {
    throw new Error(`核心语义包契约不兼容:${root}`);
  }
  if (contentHash(core.cards) !== core.content_sha256)
    throw new Error(`核心语义包 hash 不匹配:${root}`);
  if (
    surfaces.schema_version !== 1 ||
    surfaces.package !== "oc-cockpit-surfaces" ||
    !Array.isArray(surfaces.cards)
  ) {
    throw new Error(`页面语义包契约不兼容:${root}`);
  }
  return { core, surfaces };
}

function fullCatalog(): SemanticCard[] {
  const failures: string[] = [];
  for (const root of roots()) {
    try {
      const { core, surfaces } = readPackages(root);
      const cards = [
        ...core.cards.map((card) => ({
          ...card,
          source_repo: "one-creator" as const,
        })),
        ...surfaces.cards.map((card) => ({
          ...card,
          source_repo: "oc-cockpit" as const,
        })),
        ...semanticCardsForTools().map((card) => ({
          ...card,
          source_repo: "oc-cockpit" as const,
        })),
      ].sort((left, right) => left.id.localeCompare(right.id));
      const ids = new Set<string>();
      for (const card of cards) {
        if (ids.has(card.id)) throw new Error(`语义卡重复:${card.id}`);
        ids.add(card.id);
      }
      for (const card of cards) {
        const refs = [
          ...(card.objects ?? []),
          ...Object.values(card.relations ?? {}).flat(),
        ];
        const missing = refs.filter((ref) => !ids.has(ref));
        if (missing.length)
          throw new Error(`${card.id} 含悬空引用:${missing.join(",")}`);
      }
      return cards;
    } catch (error) {
      failures.push(
        `${root}:${error instanceof Error ? error.message : String(error)}`,
      );
    }
  }
  throw new Error(`本地语义资源不可用:${failures.join(" | ")}`);
}

function project(
  cards: readonly SemanticCard[],
  audience: SemanticAudience,
): SemanticCard[] {
  const visible = cards.filter(
    (card) =>
      card.audiences.includes(audience) &&
      (audience !== "partner" || card.exposure !== "private"),
  );
  const ids = new Set(visible.map((card) => card.id));
  return visible.map((card) => ({
    ...card,
    ...(card.objects
      ? { objects: card.objects.filter((ref) => ids.has(ref)) }
      : {}),
    ...(card.relations
      ? {
          relations: Object.fromEntries(
            Object.entries(card.relations)
              .map(([name, refs]) => [name, refs.filter((ref) => ids.has(ref))])
              .filter(([, refs]) => refs.length > 0),
          ),
        }
      : {}),
  }));
}

export function loadSemanticCatalog(
  audience: SemanticAudience,
): SemanticCatalog {
  const found = cache.get(audience);
  if (found) return found;
  const cards = project(fullCatalog(), audience);
  const revision = contentHash(cards);
  const catalog = {
    revision,
    cards,
    byId: new Map(cards.map((card) => [card.id, card])),
  };
  cache.set(audience, catalog);
  return catalog;
}

export function clearSemanticCatalogCache(): void {
  cache.clear();
}
