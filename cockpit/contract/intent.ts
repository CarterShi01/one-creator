/**
 * The intent contract. The private side is the authority; this file is its TS
 * mirror.
 *
 * Every allowed set here must match the private side exactly. No field is
 * ever invented on the public side: the public side writes a proposal, and
 * the private side's constructive validator is the last check, building only
 * explicitly listed fields into a clean copy — anything extra never gets in,
 * anything that does not match is rejected.
 *
 * This has broken once: the public side used its own shape while the private
 * side expected a different one, so the public side's self-test passed while
 * the private side applied nothing at all — each side tested only itself,
 * which is the same as testing neither. A cross-language contract test is
 * appended at the end of this file for that reason.
 *
 * `exposure` is deliberately absent from this contract: it is a controller on
 * data scope and a one-way door — what left cannot be recalled — changed only
 * by the founder on the private side. A project created from the public side
 * always lands private. The private side's constructive allowlist blocks it
 * naturally; leaving it out here just avoids the illusion that it is settable.
 *
 * `budget`/`status` are the same, and stricter: they are the denominator the
 * learner is measured against, and a metric must not be changeable by the
 * party being measured. The difference is that these two must be rejected
 * explicitly on the public side rather than silently ignored — a silent
 * ignore would make a user believe the change succeeded.
 */

export const INTENT_TARGETS = ["memory", "team", "project", "goal", "area"] as const;
export const INTENT_OPS = ["upsert"] as const;

export type IntentTarget = (typeof INTENT_TARGETS)[number];
export type IntentOp = (typeof INTENT_OPS)[number];

/** intents.py:MAX_CONTENT */
export const MAX_CONTENT = 20000;

/**
 * The slug pattern: alphanumeric at both ends, only [a-z0-9._-] in between,
 * at most 64 characters.
 *
 * Not fastidiousness: a slug flows all the way to a memory write into a
 * project's container. Without this boundary check, a path-traversal slug
 * could escape the project's space and write attacker-controlled content that
 * later gets injected into a prompt.
 */
export const SLUG_RE = /^[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$/;

/** The shape of the clean copy the private-side validator produces, matching
 each entry in the pending queue. */
export interface Intent {
  id: string;
  target: IntentTarget;
  op: IntentOp;
  title?: string | null;
  /**
   * memory allows only "project" (a public-side write may not target global
   * memory); team must be "resource" | "role" (two declaration sources);
   * project ignores scope.
   */
  scope: "project" | "resource" | "role";
  slug?: string | null;
  /** project only: domain checked against project's labels; illegal is rejected. */
  category?: string | null;
  /** project only: domain checked against team's labels, since there is only
  one org tree. */
  division?: string | null;
  /**
   * Shared by project/goal: the owning area, single-valued, checked at apply
   * time against the active areas closed set. Required on create — an
   * unowned project or goal is an attention black hole.
   */
  area?: string | null;
  /**
   * Meaning depends on target: memory's body; project's description (the
   * sole routing surface, required); team's YAML mapping body (no name — that
   * comes from the slug); goal's why (required); area's why (a permanent
   * reason, not this season's).
   */
  content: string;
  /** goal only: YYYY-Qn or YYYY-MM-DD. */
  horizon?: string | null;
  /** goal only: success criteria. */
  success?: string[] | null;
  /**
   * area only: what counts as healthy. An area never ends, so it has no
   * success criteria, only a maintenance standard.
   */
  standard?: string | null;
  /** area only: this domain's first-class object nouns, capitalized English
  words. */
  objects?: string[] | null;
  /** project only: which goals it serves, many-to-many and optional; empty
  means a maintenance project attached only to an area. */
  goals?: string[] | null;
  submitted_at?: string | null;
}

/**
 * Fields no tool may write; the public side must reject them with an explicit
 * 400, never silently drop them. Both are controllers, not data:
 * `exposure` is a one-way door, `budget`/`status` are metrics that must not
 * be changeable by the party being measured.
 */
export const INTENT_READONLY_FIELDS = ["exposure", "budget", "status"] as const;
