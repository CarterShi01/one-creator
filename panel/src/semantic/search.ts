import type { BotContext } from "../../../contract/consult.js";
import type { SemanticCard } from "../../../contract/semantic.js";
import type { SemanticCatalog } from "./catalog.js";

export interface SemanticSearchResult {
  catalogRevision: string;
  cards: SemanticCard[];
}

const VIEW_CARD: Record<string, string> = {
  home: "surface.cockpit.home",
  act: "surface.cockpit.act",
  runs: "surface.cockpit.runs",
  workitem: "surface.cockpit.workitem",
  run: "surface.cockpit.run",
  records: "surface.cockpit.records",
  map: "surface.cockpit.map",
  goals: "surface.cockpit.goals",
  projects: "surface.cockpit.projects",
  team: "surface.cockpit.team",
  infra: "surface.cockpit.infra",
  onboarding: "surface.cockpit.onboarding",
};

function normalize(value: string): string {
  return value.toLocaleLowerCase().replaceAll(/\s+/g, " ").trim();
}

function asciiTerms(query: string): string[] {
  return [...new Set(normalize(query).match(/[a-z][a-z0-9._-]{1,}/g) ?? [])];
}

function hanTerms(query: string): string[] {
  const terms = new Set<string>();
  for (const chunk of normalize(query).match(/[\u3400-\u9fff]{2,}/g) ?? []) {
    for (let index = 0; index < chunk.length - 1; index += 1) {
      terms.add(chunk.slice(index, index + 2));
    }
  }
  return [...terms];
}

function score(card: SemanticCard, query: string, context?: BotContext): number {
  const q = normalize(query);
  const aliases = [card.title, ...(card.aliases ?? [])].map(normalize);
  const tags = [card.id, card.domain, ...(card.tags ?? [])].map(normalize);
  const detail = normalize([
    card.summary,
    card.meaning ?? "",
    card.purpose ?? "",
    ...(card.not ?? []),
    ...(card.intent_examples ?? []),
  ].join(" "));
  let value = 0;
  if (q === normalize(card.id)) value += 200;
  if (context && VIEW_CARD[context.view] === card.id) value += 70;
  if (context?.selection && [card.id, ...aliases, ...tags].some((item) => item.includes(normalize(context.selection!)))) {
    value += 25;
  }
  for (const alias of aliases) {
    if (q === alias || (alias.length >= 2 && q.includes(alias))) {
      value += alias === normalize(card.title) ? 60 : 45;
    }
  }
  for (const term of asciiTerms(q)) {
    if (aliases.some((item) => item.includes(term))) value += 25;
    else if (tags.some((item) => item.includes(term))) value += 16;
    else if (detail.includes(term)) value += 6;
  }
  for (const term of hanTerms(q)) {
    if (aliases.some((item) => item.includes(term))) value += 10;
    else if (detail.includes(term)) value += 3;
  }
  if (q.length >= 2 && detail.includes(q)) value += 30;
  return value;
}

export function searchSemanticCatalog(
  catalog: SemanticCatalog,
  query: string,
  context?: BotContext,
  limit = 6,
): SemanticSearchResult {
  const ranked = catalog.cards
    .map((card) => ({ card, score: score(card, query, context) }))
    .filter((item) => item.score > 0)
    .sort((left, right) => right.score - left.score || left.card.id.localeCompare(right.card.id));

  const selected: SemanticCard[] = [];
  const seen = new Set<string>();
  const add = (card: SemanticCard | undefined): void => {
    if (card && !seen.has(card.id) && selected.length < limit) {
      selected.push(card);
      seen.add(card.id);
    }
  };
  if (context) add(catalog.byId.get(VIEW_CARD[context.view] ?? ""));
  for (const item of ranked) add(item.card);

  const seeds = [...selected];
  for (const card of seeds) {
    for (const refs of Object.values(card.relations ?? {})) {
      for (const ref of refs) add(catalog.byId.get(ref));
    }
  }
  if (selected.length === 0) {
    add(catalog.byId.get("concept.system.one-creator"));
    add(catalog.byId.get("concept.system.cockpit"));
  }
  return { catalogRevision: catalog.revision, cards: selected };
}
