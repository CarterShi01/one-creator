export const NAV_KEYS = [
  "home",
  "act",
  "runs",
  "workitem",
  "run",
  "runtime",
  "cron",
  "map",
  "goals",
  "projects",
  "team",
  "infra",
  "notebook",
  "memory",
  "desk",
  "storage",
  "onboarding",
] as const;

export type DomainKey = "goals" | "projects" | "team" | "infra";
export type GuideKey = "onboarding";

/**
 * Another entry in the third section: what I've already figured out.
 * Notebook is its read-only browsing surface.
 *
 * Same section as the guide entries, not folded into the domain keys, for
 * the exact same reason stated there: a domain badge answers only "how
 * many need you," and notebook never carries an exception — mixing it in
 * would corrupt what the badge means.
 *
 * Read-only. Editing still happens in the external editor — this only
 * reverses the "no page at all" decision, keeping the "no in-cockpit
 * editor" rule intact. Writes go through the existing capture path (bot
 * and the action plane).
 */
export type LoreKey = "notebook" | "memory" | "storage";

/**
 * Central Desk — the principal's file space under Storage custody.
 *
 * Split out of the lore keys rather than left among them. That group's own
 * definition, stated above, is "what I've already figured out": a notebook, a
 * memory, a prior. Central storage is not a conclusion, it is where bytes
 * live — a place you put things and fetch things, used in the middle of work
 * rather than consulted after it. Filing it under conclusions was the reason
 * it read as a minor accessory to the notebook instead of a storage surface.
 *
 * It stays out of the domain keys for the unchanged reason given there: it
 * never carries an exception, and a domain badge answers only "how many need
 * you." Its own section is the only honest place left.
 */
export type StoreKey = "desk";

/**
 * The left column's first section: the human-agent boundary. Two
 * opposite-direction compilation surfaces, placed together so they read as
 * a pair. Inbox is the system talking to me (compression: unbounded state
 * into an exception decidable at a glance, for a person). Action is me
 * talking to the system (amplification: a vague sentence into structured
 * context with intent most salient, for an agent).
 *
 * This pair is the actual daily main loop, so it occupies the top two
 * slots; the mobile bottom bar uses the same order.
 */
export type EdgeKey = "home" | "act";

/**
 * The left column's second section: things already running. Tasks are
 * work I've handed off (the WorkItem business layer); scheduled are
 * things running on their own, needing no handoff from me (cron).
 *
 * This entry's label was renamed to align with how people actually refer
 * to it; the object on the page itself is still a WorkItem — an entry
 * label need not match the object name. To free up the word for this
 * label, a receipt type's own label and a scheduled-page column header
 * were each renamed too, so each word has exactly one referent.
 */
export type FlowKey = "runs" | "cron";

/** Omnigent's execution workbench.  The view is hosted by Cockpit, while
 * every live request inside it goes browser → Omnigent Server directly. */
export type RuntimeKey = "runtime";

/** The left column's clickable navigation items, excluding map drill-down
 and detail sub-routes. */
export type RailKey = EdgeKey | FlowKey | RuntimeKey | LoreKey | StoreKey;

/** The active surface, listed separately since the mobile bottom bar and
 command palette need to reference it on its own. */
export type ActKey = "act";
export type NavKey = (typeof NAV_KEYS)[number];
