/**
 * The L2 session contract.
 *
 * The panel stores nothing at all: the session index lives on the private
 * side, and the panel only forwards. The criterion is that anything needing
 * to be remembered belongs to the private side; anything answered within one
 * screen stays on the panel — session persistence is remembering by
 * definition.
 *
 * The cost of storing it on the panel would be real: the panel runs on a
 * publicly exposed machine with no persistent state by design, and storing it
 * there would add the public surface's first file on disk, lose everything on
 * a machine change or reinstall, and leak history along with a compromise.
 *
 * The private side stores only the index and each turn's question text, never
 * the answer body — the answer lives in the panel's run store, with a TTL.
 * After expiry, the list can still say what was asked; the answer is honestly
 * marked expired rather than fabricated from elsewhere. The rule that the
 * cockpit holds no conversation truth still holds across multi-turn sessions.
 *
 * `hermes_session_id` is only an optional provider session correlation key;
 * it never changes which side is authoritative for the OC session index.
 *
 * `anchor` is where this can beat a plain chat history: a long-lived
 * conversation is almost always about a specific object — a project, an idea,
 * a WorkItem. Attached, the session list is not a flat timeline but grouped
 * by object, so opening a project shows every conversation about it directly.
 * A flat list cannot do that, because it has no object system. Do not copy
 * that flat list; it is a compromise, not a strength.
 *
 * Boundaries: the public side keeps only the active session window, with
 * history pulled on demand — the cockpit is not a session archive. A
 * partner's sessions are fully isolated, sharing no pool and never seeing
 * another's list, enforced on the private side, where fetching someone
 * else's and fetching a non-existent one return the same not_found. Session
 * bodies are uncensored free text, under the same isolation principle as the
 * notebook inbox — only a conclusion that has passed the promotion gate is
 * fit to enter an agent's injected context. So the private-side storage
 * location is deliberately outside the git backup allowlist, at the cost of
 * not being backed up.
 */

import type { ActionRuntime } from "./action-flow.js";

/** The type of object a session attaches to. `idea` is not one of the five
 domains; it is a candidate that has not yet become a project. */
export const SESSION_ANCHOR_KINDS = [
  "project",
  "workitem",
  "goal",
  "area",
  "idea",
] as const;
export type SessionAnchorKind = (typeof SESSION_ANCHOR_KINDS)[number];

export interface SessionAnchor {
  kind: SessionAnchorKind;
  /** The object's slug/key, aligned with the snapshot's own naming rather than a
  separate address scheme. */
  slug: string;
  label?: string;
}

export interface SessionRef {
  schema_version: 1;
  /** The cockpit-side identifier, e.g. `sess-<uuid>`. */
  id: string;
  /**
   * An optional Hermes provider session identifier, not the OC session
   * authority. Empty means no provider-native session is associated.
   */
  hermes_session_id: string | null;
  runtime: ActionRuntime;
  anchor?: SessionAnchor;
  /** A one-line excerpt of the first turn's question, for list readability
  only — not title generation, which is a separate application-layer capability. */
  preview: string;
  created_at: string;
  updated_at: string;
  /** Which actions ran in this session, for tracing back what a conversation
  ultimately produced. */
  flow_ids: readonly string[];
}

export interface SessionCreateRequest {
  /** The first turn's input. An empty string opens an empty session, allowed
  but shown as "not started" in the list. */
  question: string;
  anchor?: SessionAnchor;
  /** Carried over when promoted from the floating panel, using the current
  one-off exchange as the first turn. */
  adopt_run_id?: string;
}

/**
 * One turn in a session: the question text plus a run pointer, never the
 * answer body.
 *
 * A run has its own TTL and a session must outlive it. A pointer alone would
 * mean opening history days later shows a row of empty shells; keeping the
 * question text means at least "what was asked" survives. The answer is
 * best-effort — fetched if the run still exists, honestly marked expired
 * otherwise, never fabricated from elsewhere. The cockpit-holds-no-truth rule
 * is not broken here.
 */
export interface SessionTurn {
  question: string;
  run_id: string;
  flow_id?: string;
  at: string;
}

/** A list item is a SessionRef; detail adds turns. Bodies still live on the
 private side / run store; only pointers and question text are here. */
export interface SessionDetail extends SessionRef {
  turns: readonly SessionTurn[];
}

export interface SessionAppendTurnRequest {
  question: string;
  run_id: string;
  flow_id?: string;
}

/**
 * The grouped shape of the session list, the advantage over a flat history
 * (see the module docstring).
 *
 * Sessions with no anchor fall into an "unattached" group, sorted by recent
 * update — that group is the familiar flat list, a fallback, not the main
 * view: a genuinely long-lived conversation is always about some object, and
 * attaching it there is how it gets found again.
 */
export interface SessionGroup {
  /** `null` means unattached. */
  anchor: SessionAnchor | null;
  sessions: readonly SessionRef[];
}

/**
 * The split between the floating panel and the action plane.
 *
 * |               | Floating panel     | Action plane            |
 * |---------------|---------------------|--------------------------|
 * | interaction   | one-off, stateless  | multi-turn, stateful     |
 * | capability    | navigation + Q&A    | guided flows (read+write)|
 * | session       | none, ephemeral     | present                  |
 * | write         | zero                | present                  |
 *
 * Zero write permission on the floating panel is a clean security boundary:
 * every write, including capturing a thought, happens in the action plane.
 * There is exactly one bridge — promotion: the floating panel recognizes this
 * is an L1 action and navigates into the action plane, pre-filled.
 */
export const FLOATING_RAIL_WRITE_ALLOWED = false as const;
