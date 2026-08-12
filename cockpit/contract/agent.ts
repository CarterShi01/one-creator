/**
 * The agent relay contract: the event and control plane between the cockpit
 * and a backend Hermes agent.
 *
 * The overarching principle: the cockpit only navigates pages and explains;
 * everything else — asking or directing the system to act — routes through
 * MCP to the backend, which holds all data and every tool (shell, files,
 * MCP, sub-agents), while the cockpit only ever holds a 60-second-cached
 * metadata projection.
 *
 * The path: browser via SSE to the panel, via MCP to the private side, via
 * HTTP to the gateway.
 *
 * Event vocabulary is passed through unchanged, never a second invented
 * set — the types below are a TypeScript mirror of the upstream RFC's own
 * envelope, not a redesign. When upstream adds an event, it is marked
 * unknown here, so the cockpit can see "there is something I don't
 * recognize" rather than going silently blind.
 *
 * Contract fields must never be changed unilaterally in this repo — any
 * change requires aligning with the private side first, where the
 * corresponding module is a constructive allowlist: nothing exists there
 * unless explicitly picked.
 */

/** The closed set of event families from the upstream RFC. */
export const AGENT_EVENT_TYPES = [
  "run.started", "status",
  "token.delta",
  "reasoning.delta", "reasoning.done",
  "progress",
  "tool.started", "tool.updated", "tool.done",
  "approval.requested", "approval.resolved",
  "clarify.requested", "clarify.resolved",
  "title.updated",
  "usage.updated", "usage.final",
  "error", "done",
  // the deployed gateway actually emits a different set of names than
  // documented, observed in live testing. The private side's known-types
  // set was updated at the time; this file's mirror was not — producing a
  // complete silent-blindness chain: the private side recognized them and
  // never marked them unknown, the panel passed them through unchanged, the
  // frontend's switch had no matching case, the body fell into the default
  // branch and was dropped, and the counter meant to expose "the cockpit
  // went blind" stayed at zero because nothing was ever marked unknown. Net
  // effect: the backend genuinely finished, and the browser's answer area
  // stayed empty. The alignment between this closed set and its consumers
  // is now guarded continuously by a selftest
  "message.delta", "reasoning.available",
  "run.completed", "run.failed", "run.cancelled", "run.canceled",
  "message.raw",
  // observed in a live probe: the gateway uses this name for tool completion
  "tool.completed",
] as const;

export type AgentEventType = (typeof AGENT_EVENT_TYPES)[number];

/** The closed set from the upstream RFC's reconnect metadata. unknown
 means unrecognized, never guessed. */
export const AGENT_RUN_STATUS = [
  "queued", "running", "awaiting_approval", "awaiting_clarify", "paused",
  "cancelling", "cancelled", "failed", "completed", "expired", "unknown",
  // the deployed gateway returns a started status when a run begins,
  // per the same live testing
  "started",
] as const;

export type AgentRunStatus = (typeof AGENT_RUN_STATUS)[number];

/**
 * One run event. `seq` is monotonic per run, and `event_id` can serve as a
 * cursor. Delivery is at-least-once — consumers deduplicate by run_id plus
 * seq, once in the panel and once in the frontend.
 */
export interface AgentEvent {
  event_id: string | null;
  seq: number;
  run_id: string | null;
  session_id: string | null;
  /** A known type uses the closed set; an unknown type is carried back
  unchanged and marked unknown. */
  type: AgentEventType | string;
  created_at: number | null;
  terminal: boolean;
  payload: Record<string, unknown>;
  /** Upstream added an event the cockpit does not yet recognize — marked, never dropped. */
  unknown?: true;
}

/** Reconnect metadata, fetched first after a disconnect, then resumed
 from last_event_id. */
export interface AgentRun {
  run_id: string | null;
  session_id: string | null;
  status: AgentRunStatus;
  last_event_id: string | null;
  terminal_state: string | null;
  active_controls: string[];
  pending_approval_id: string | null;
  pending_clarify_id: string | null;
}

/**
 * Approval options, deliberately excluding an "always" choice: upstream
 * supports it, but it writes a persistent cross-session allowlist,
 * permanently loosening a shell-capable agent from a single click —
 * unacceptable on the public side. The same reasoning excludes a
 * blanket-approve option. The restriction is enforced twice, once on the
 * panel and once on the private side, in depth.
 */
export const AGENT_APPROVAL_CHOICES = ["once", "session", "deny"] as const;
export type AgentApprovalChoice = (typeof AGENT_APPROVAL_CHOICES)[number];

/** steer injects at the next tool boundary without interrupting; queue
 waits until this turn finishes. */
export const AGENT_MESSAGE_MODES = ["steer", "queue"] as const;
export type AgentMessageMode = (typeof AGENT_MESSAGE_MODES)[number];

/**
 * Starts a backend run.
 *
 * `profile`/`model`/`provider`/`toolsets` were removed — they used to be
 * browser-supplied free strings, violating the rule elsewhere that an
 * allowlist is a constant, never a parameter a person or a model can freely
 * set. The cockpit always sends one constant profile; switching identity
 * goes through a build-time closed-set dropdown instead.
 */
export interface AgentRunStartRequest {
  message: string;
  session_id?: string;
  /** Which project directory to work in — a location, not an identity,
  so this one stays. */
  workspace?: string;
}

/** An SSE frame; `kind` lets the frontend dispatch at a glance, never guessing. */
export type AgentStreamFrame =
  | { kind: "events"; events: AgentEvent[]; cursor: string | null; status: AgentRunStatus | null }
  | { kind: "run"; run: AgentRun }
  /**
   * A failure of the relay itself, not a run failure. The four cases must
   * stay distinguishable — collapsing them into one generic "error" is the
   * most expensive mistake on this path: unconfigured, missing key,
   * unreachable, and run failed each call for a different action.
   */
  | { kind: "relay-error"; code: string; message: string };

/** Terminal detection: any terminal event, or a status landing in the
 terminal closed set. */
export const AGENT_TERMINAL_STATUS: readonly AgentRunStatus[] = [
  "cancelled", "failed", "completed", "expired",
];
