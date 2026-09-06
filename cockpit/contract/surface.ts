export const NAV_KEYS = [
  "home",
  "assistant",
  "act",
  "workbench",
  "runtime-center",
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
 * Notebook contains a primary conversational management surface and a peer
 * read-only raw-material browser.
 *
 * Same section as the guide entries, not folded into the domain keys, for
 * the exact same reason stated there: a domain badge answers only "how
 * many need you," and notebook never carries an exception — mixing it in
 * would corrupt what the badge means.
 *
 * The browser itself is read-only. Obsidian remains the primary direct editor;
 * Cockpit writes are conversational and pass through Notebook Hermes and the
 * OC MCP Notebook Authority rather than a public filesystem or rich editor.
 */
export type LoreKey = "notebook" | "memory" | "storage";

/** @deprecated Legacy direct route. Desk now lives at onboarding/files. */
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
export type EdgeKey = "home" | "assistant";

/** @deprecated Legacy direct routes folded into parent surfaces. */
export type FlowKey = "cron" | "runtime-center";

/** Work domain containing runtime control/observation and live execution. */
export type RuntimeKey = "workbench";

/** The left column's clickable navigation items, excluding map drill-down
 and detail sub-routes. */
export type RailKey = EdgeKey | FlowKey | RuntimeKey | LoreKey | StoreKey;

/** The active surface, listed separately since the mobile bottom bar and
 command palette need to reference it on its own. */
export type ActKey = "assistant";
export type NavKey = (typeof NAV_KEYS)[number];
