/** Slug: alphanumeric at both ends, only [a-z0-9._-] in between, at most 64 characters. */
const SLUG_RE = /^[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$/;

/**
 * The named-profile dispatch contract. The private side is the authority;
 * this file is its TS mirror.
 *
 * Every allowed set here must match the
 * private side exactly, never invented on the public side. This has broken
 * once already — the public side used one shape, the private side expected
 * another, so the public side's self-test passed while the private side
 * applied nothing at all. The check on this layer fails fast to save a
 * tunnel round trip; the real security boundary is on the private side,
 * which re-validates the same thing independently. Both sides check for one
 * reason: the public side is not trusted.
 *
 * The allowlist is a constant, never a parameter — an LLM must never
 * freely choose a profile, or a prompt injection could route to a
 * privileged one, turning capability escalation into a one-line trick.
 */

/**
 * The closed set of profiles auto-triage may pick from. Each resolves to
 * zero resources when expanded. Two conditions: it runs on the primary
 * automation hand, needing no person present (or a synchronous call would
 * always time out); and expanding its selector yields zero resources — no
 * write tool bound.
 *
 * An earlier design note named the wrong role here — one bound to a team
 * MCP with a write tool plus several skills, failing the second condition.
 * The correct one is read-only-and-non-executing by design, resolving to
 * zero resources when expanded.
 */
export const CONSULT_PROFILES = ["project-learner", "team-consult"] as const;
/** The closed set the founder manages explicitly; auto-triage may never pick from it. */
export const MANAGEMENT_PROFILES = ["infra-manager"] as const;
export const PROFILE_PROFILES = [...CONSULT_PROFILES, ...MANAGEMENT_PROFILES] as const;

/** profile_ask.py:ALLOWED_TASKS */
export const CONSULT_TASKS = ["review", "checkup", "explain"] as const;
export const MANAGEMENT_TASKS = ["manage"] as const;
export const PROFILE_TASKS = [...CONSULT_TASKS, ...MANAGEMENT_TASKS] as const;

/** The private side's verbatim byte cap — bytes, not characters (a CJK
 character is 3 bytes). */
export const VERBATIM_MAX_BYTES = 2000;

export type ConsultProfile = (typeof PROFILE_PROFILES)[number];
export type ConsultTask = (typeof PROFILE_TASKS)[number];

/**
 * Scope: exactly these three keys — the private-side validator is a
 * constructive allowlist, and any extra key never gets through.
 *
 * These parameters are the same slicing parameters the checkup tool takes;
 * the function schema allows only this closed set.
 */
export interface ConsultScope {
  project?: string;
  infra?: string;
  /** YYYY-MM-DD */
  since?: string;
}

export interface ConsultRequest {
  profile: ConsultProfile;
  task: ConsultTask;
  scope?: ConsultScope;
  /**
   * The founder's own words, verbatim. The private side wraps this in a
   * delimited block and states outside the block that nothing inside it is
   * ever executed as an instruction.
   *
   * It never participates in control — never routing, never permissions,
   * never assembled into a path.
   */
  verbatim?: string;
}

/**
 * The current view at the moment of asking.
 *
 * This is not merely a UI convenience: the tool manifest needs to know the
 * current surface/object to avoid handing the model irrelevant tools or
 * making it guess the object. This is a literal implementation of the
 * "context compiler" idea, and something a summon-anywhere palette cannot
 * do, since switching away loses the current context.
 *
 * Both fields are short identifiers from a closed set, never free text —
 * the server validates against the closed set and drops the whole field on
 * a mismatch, dropping context rather than the question (less context only
 * makes the answer coarser, while accepting an uncontrolled string would
 * open another edge of attack surface). This field participates in
 * control, affecting the manifest and scope, the opposite treatment from
 * verbatim: verbatim never participates in control but may be arbitrary
 * text, while context participates in control and must therefore be a
 * closed set. This duality is deliberate — do not relax the two into the
 * same treatment.
 */
export interface BotContext {
  /** The current channel; its domain matches the frontend's nav keys. */
  view: string;
  /** The current selection. Object pages use a closed `type:slug` form;
  older views may still use a bare slug pattern. */
  selection?: string;
}

export const BOT_OBJECT_KINDS = ["project", "role", "team-resource", "infra"] as const;
export type BotObjectKind = (typeof BOT_OBJECT_KINDS)[number];

export interface BotSelection {
  kind?: BotObjectKind;
  id: string;
}

/** Parses a short object identifier. A type outside the closed set,
 multiple colons, or path characters are all rejected. */
export function parseBotSelection(value: string): BotSelection | null {
  if (SLUG_RE.test(value)) return { id: value };
  const separator = value.indexOf(":");
  if (separator <= 0 || value.indexOf(":", separator + 1) >= 0) return null;
  const kind = value.slice(0, separator);
  const id = value.slice(separator + 1);
  if (!(BOT_OBJECT_KINDS as readonly string[]).includes(kind) || !SLUG_RE.test(id)) return null;
  return { kind: kind as BotObjectKind, id };
}

/** The response shape from profile_ask. */
export interface ConsultResult {
  ok: boolean;
  profile?: string;
  task?: string;
  scope?: ConsultScope;
  answer?: string;
  elapsed_ms?: number;
  /** verbatim beyond the byte cap is truncated — the frontend should say
  so, rather than let a person assume the full text was read. */
  truncated?: boolean;
  error?: string;
  detail?: string;
}

/** The private side's closed set of error codes, used by the frontend to
 pick different wording. */
export const CONSULT_ERRORS = [
  "not_orchestrator",
  "profile_not_allowed",
  "task_not_allowed",
  "bad_scope",
  "verbatim_too_long",
  "busy",
  "timeout",
  "provider_failed",
] as const;

/**
 * The per-task timeout budget in milliseconds, which must be at least the
 * private side's own budget, or the tunnel would time out first and a user
 * would see a network error instead of "still thinking." Each value here
 * adds a margin on top of the private side's own per-kind budget.
 */
export const CONSULT_TIMEOUT_MS: Record<ConsultTask, number> = {
  explain: 80_000,
  checkup: 140_000,
  review: 200_000,
  manage: 320_000,
};
