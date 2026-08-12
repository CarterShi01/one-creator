import type { CockpitSnapshot } from "../../contract/cockpit.js";
import { enumerablePageFilters, PAGE_FILTERS } from "../../contract/page-filters.js";
import type { UiActionCall } from "../../contract/ui-action.js";
import { DOMAINS, EDGE, FLOW, GUIDES, type NavKey } from "./nav";

/**
 * The navigation destination index — the one thing about the cockpit that
 * cannot be replaced by anything else.
 *
 * Why this file exists: the capability to reach any object in the snapshot
 * already existed, but the entry point was inverted. A fast, static
 * command-palette index used to cover only a handful of left-column
 * labels, instant and deterministic, while the full set of hundreds of
 * destinations was reachable only through a model round trip plus an
 * "act on my behalf" click. So the highest-frequency intent in the product
 * — "take me to X" — took the longest path. This file wires the full
 * index onto the fast index's entry point: the command palette feeds the
 * action executor directly, zero model, zero quota, zero rate limiting.
 *
 * One index, one executor, three entry points: destinations are enumerated
 * once here, and execution always goes through the same action executor,
 * which carries its own closed-set validation and a post-execution URL
 * re-read for verification. All three entry points — typing into the
 * palette, asking the assistant, clicking a reference — share this one
 * path. Navigation is never given a second path, since two paths would
 * eventually disagree on the same reference, and that is one of the
 * hardest kinds of distrust to debug.
 *
 * Identity: the destination index is not narrowed by identity —
 * authenticated users carry no capability difference between them.
 * Isolation between users lives on the data side (a snapshot scoped by
 * principal and row-filtered by ownership), not in which destinations
 * are offered.
 */

export interface Destination {
  /** A stable key, for React lists. */
  id: string;
  /** The primary title, the line a user actually reads. */
  label: string;
  /** Gray text on the right: what category this is, or what you'll see
  once there. */
  hint: string;
  /**
   * The sequence of calls handed to the action executor on selection, run
   * in order, stopping at the first failure.
   *
   * Why a sequence rather than a single call: applying a filter in the
   * executor requires already being on that page — it changes the current
   * view's filter, it does not navigate and then filter. But invoking a
   * filter destination from the palette can start from any page, so a
   * filter destination is naturally a navigate step followed by an
   * apply-filter step. Split into a sequence rather than adding a
   * "navigate along the way" side channel to the executor: each action in
   * the executor guards only its own semantics, and composition happens at
   * the caller, not inside the gate.
   */
  calls: UiActionCall[];
  /** Used for sorting: smaller ranks first. Channels before objects before
  filters before evidence. */
  rank: number;
}

const KIND_LABEL: Record<string, string> = {
  area: "领域",
  goal: "目标",
  project: "项目",
  role: "角色",
  "team-resource": "团队资源",
  infra: "基础设施",
};

/** Every selectable object in the snapshot — must cover the exact same
 set as the executor's own existence check, never only half of it. */
function objectDestinations(snapshot: CockpitSnapshot): Destination[] {
  const out: Destination[] = [];
  const push = (kind: string, id: string, label: string): void => {
    const ref = `${kind}:${id}`;
    out.push({
      id: `obj:${ref}`,
      label,
      hint: KIND_LABEL[kind] ?? kind,
      calls: [{ id: "ui.select-object", params: { object_ref: ref } }],
      rank: 2,
    });
  };

  for (const group of snapshot.projects) {
    for (const project of group.projects) push("project", project.slug, project.title || project.slug);
  }

  for (const area of snapshot.areas) push("area", area.slug, area.title || area.slug);
  for (const goal of snapshot.goals) push("goal", goal.slug, goal.title || goal.slug);
  for (const role of snapshot.team.portal?.roster ?? []) push("role", role.name, role.name);
  for (const resource of snapshot.team.portal?.resources ?? []) push("team-resource", resource.name, resource.name);
  for (const group of snapshot.infra) {
    for (const item of group.items) push("infra", item.name, item.title || item.name);
  }
  return out;
}

/** Every enumerable filter's (view, key, value) triple, emitted from the
 single source of truth for page filters. */
function filterDestinations(): Destination[] {
  return enumerablePageFilters().map(({ view, key, value, what }) => ({
    id: `filter:${view}.${key}=${value}`,
    label: `${view} · ${key}=${value}`,
    hint: what,
    calls: [
      // navigate to the page first, then apply the filter — see the
      // Destination.calls comment
      { id: "ui.navigate", params: { view: view as NavKey } },
      { id: "ui.apply-filter", params: { view, key, value } },
    ],
    rank: 3,
  }));
}

export function buildDestinations(snapshot: CockpitSnapshot): Destination[] {
  const channels = [...EDGE, ...FLOW, ...DOMAINS, ...GUIDES];

  const channelDests: Destination[] = channels.map((d) => ({
    id: `nav:${d.key}`,
    label: d.label,
    hint: "频道",
    calls: [{ id: "ui.navigate", params: { view: d.key as NavKey } }],
    rank: 1,
  }));

  return [
    ...channelDests,
    ...objectDestinations(snapshot),
    ...filterDestinations(),
  ];
}

/**
 * Matching is deliberately substring-only, never fuzzy.
 *
 * Fuzzy matching against hundreds of candidates would rank unrelated
 * results above relevant ones, breaking navigation's trust contract:
 * what you typed should be what shows up. Better to recall less than to
 * rank wrong.
 */
export function matchDestinations(all: Destination[], query: string, limit = 40): Destination[] {
  const q = query.trim().toLowerCase();
  if (!q) return all.filter((d) => d.rank === 1);
  const hit = all.filter(
    (d) => d.label.toLowerCase().includes(q) || d.hint.toLowerCase().includes(q) || d.id.toLowerCase().includes(q),
  );
  return hit.sort((a, b) => a.rank - b.rank || a.label.localeCompare(b.label)).slice(0, limit);
}

/** For self-checking: total destination count and per-category counts,
 used by e2e and smoke assertions. */
export function destinationStats(all: Destination[]): Record<string, number> {
  return {
    total: all.length,
    channels: all.filter((d) => d.rank === 1).length,
    objects: all.filter((d) => d.rank === 2).length,
    filters: all.filter((d) => d.rank === 3).length,
    knownFilterViews: Object.keys(PAGE_FILTERS).length,
  };
}
