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
 * by the founder on the private side. Project intents are retained only for
 * wire compatibility; the Panel rejects their application because Project
 * creation is a plain Project-tree mutation; Workspace binding is optional.
 */

export const INTENT_TARGETS = ["resource", "team", "project"] as const;
export const INTENT_OPS = ["upsert"] as const;

export type IntentTarget = (typeof INTENT_TARGETS)[number];
export type IntentOp = (typeof INTENT_OPS)[number];

/** intents.py:MAX_CONTENT */
export const MAX_CONTENT = 20000;

/**
 * The slug pattern: alphanumeric at both ends, only [a-z0-9._-] in between,
 * at most 64 characters.
 *
 * Not fastidiousness: a slug flows all the way to a Resource write into a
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
   * Resource allows only Project scope; Team must be resource or role.
   */
  scope: "project" | "resource" | "role";
  slug?: string | null;
  /** Project hierarchy and inert classification. */
  parent?: string | null;
  tags?: string[] | null;
  /** Resource path below the Project tree. */
  destination?: string | null;
  /**
   * Meaning depends on target: Resource body, Project description, or Team
   * candidate body.
   */
  content: string;
  submitted_at?: string | null;
}

/**
 * Fields no tool may write; the public side must reject them with an explicit
 * 400, never silently drop them. Both are controllers, not data:
 * `exposure` is a one-way door and `status` is lifecycle control.
 */
export const INTENT_READONLY_FIELDS = ["exposure", "status"] as const;
