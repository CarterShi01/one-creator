import {
  AGENT_APPROVAL_CHOICES,
  AGENT_MESSAGE_MODES,
  AGENT_RUN_STATUS,
  AGENT_TERMINAL_STATUS,
  type AgentApprovalChoice,
  type AgentEvent,
  type AgentMessageMode,
  type AgentRun,
  type AgentRunStartRequest,
  type AgentRunStatus,
} from "../../contract/agent.js";

/**
 * The panel-side boundary for the agent relay, mirroring the same approach
 * used for the board and cron modules.
 *
 * This layer does exactly four things and nothing else: uses a closed set
 * and rejects unknown keys, never passing a raw body through for the
 * private side to interpret; validates shape, since run_id flows into both
 * a URL and an MCP parameter, and any looseness there is an injection
 * surface; narrows in depth, rejecting an always-approve option again here
 * even though the private side also rejects it, so both layers hold; and
 * preserves availability semantics, since a relay failure and a run
 * failure are different things and are reported separately.
 *
 * Deliberately does not filter content: the payload carries an agent's
 * actual output — tokens and tool results — which is exactly what a user
 * is there to see. Trimming it here would mean deciding on the user's
 * behalf how much they're allowed to see. The browser renders it as
 * untrusted data, escaped by default.
 */

type Accepted<T> = { ok: true; value: T } | { ok: false; reason: string };

function object(raw: unknown): Record<string, unknown> | null {
  return raw != null && typeof raw === "object" && !Array.isArray(raw)
    ? raw as Record<string, unknown>
    : null;
}

// matches the private-side gateway client's own id pattern exactly — the
// same rule enforced on both boundaries is the established practice in
// this repo
const AGENT_ID = /^[A-Za-z0-9_][A-Za-z0-9_.:-]{0,127}$/;

export function isAgentId(raw: string): boolean {
  return AGENT_ID.test(raw);
}

function toStatus(raw: unknown): AgentRunStatus {
  const value = String(raw ?? "");
  return (AGENT_RUN_STATUS as readonly string[]).includes(value)
    ? value as AgentRunStatus
    : "unknown";
}

export function isTerminalStatus(status: AgentRunStatus): boolean {
  return AGENT_TERMINAL_STATUS.includes(status);
}

// egress shaping — the private side has already allowlisted this once,
// this layer adds depth and preserves semantics

export function buildAgentRun(raw: unknown): AgentRun | null {
  const envelope = object(raw);
  if (!envelope || envelope.ok !== true) return null;
  const source = object(envelope.run);
  if (!source) return null;
  const controls = source.active_controls;
  return {
    run_id: typeof source.run_id === "string" ? source.run_id : null,
    session_id: typeof source.session_id === "string" ? source.session_id : null,
    status: toStatus(source.status),
    last_event_id: typeof source.last_event_id === "string" ? source.last_event_id : null,
    terminal_state: typeof source.terminal_state === "string" ? source.terminal_state : null,
    active_controls: Array.isArray(controls) ? controls.map(String).slice(0, 16) : [],
    pending_approval_id: typeof source.pending_approval_id === "string" ? source.pending_approval_id : null,
    pending_clarify_id: typeof source.pending_clarify_id === "string" ? source.pending_clarify_id : null,
  };
}

export interface AgentObservation {
  events: AgentEvent[];
  cursor: string | null;
  status: AgentRunStatus | null;
}

export function buildAgentObservation(raw: unknown): AgentObservation | null {
  const source = object(raw);
  if (!source || source.ok !== true) return null;
  const items = Array.isArray(source.events) ? source.events : [];
  const events: AgentEvent[] = [];
  for (const item of items) {
    const event = object(item);
    // missing seq or type breaks dedup and ordering — the private side has
    // dropped this once already, guarded again here
    if (!event || typeof event.seq !== "number" || typeof event.type !== "string") continue;
    events.push({
      event_id: typeof event.event_id === "string" ? event.event_id : null,
      seq: event.seq,
      run_id: typeof event.run_id === "string" ? event.run_id : null,
      session_id: typeof event.session_id === "string" ? event.session_id : null,
      type: event.type,
      created_at: typeof event.created_at === "number" ? event.created_at : null,
      terminal: event.terminal === true,
      payload: object(event.payload) ?? {},
      ...(event.unknown === true ? { unknown: true as const } : {}),
    });
  }
  return {
    events,
    cursor: typeof source.cursor === "string" && source.cursor ? source.cursor : null,
    // status being absent means upstream simply didn't send it this time,
    // never unknown — the two must not be conflated
    status: source.status == null ? null : toStatus(source.status),
  };
}

// ingress validation

function requiredText(raw: unknown, field: string, max: number): Accepted<string> {
  if (typeof raw !== "string") return { ok: false, reason: `${field} 必须是字符串` };
  const value = raw.trim();
  return value && value.length <= max
    ? { ok: true, value }
    : { ok: false, reason: `${field} 长度须为 1-${max}` };
}

function optionalText(raw: unknown, field: string, max: number): Accepted<string | undefined> {
  if (raw == null || raw === "") return { ok: true, value: undefined };
  return requiredText(raw, field, max);
}

/**
 * The ingress closed set for starting a run.
 *
 * Four fields were removed entirely: profile, model, provider, and
 * toolsets. They used to be browser-supplied free strings, checked only
 * for a length cap, directly violating the rule stated elsewhere that an
 * allowlist is a constant, never a parameter — never letting a person or a
 * model freely choose a profile, since that could route to a privileged
 * one and turn capability escalation into a one-line trick.
 *
 * The cockpit now always sends exactly one constant profile, decided on
 * the private side; switching identity goes through a build-time
 * closed-set dropdown, never this free field. workspace stays, since it is
 * a location — which project directory to work in — not an identity.
 */
const START_KEYS = new Set(["message", "session_id", "workspace"]);

export function acceptAgentStart(raw: unknown, maxMessageChars: number): Accepted<AgentRunStartRequest> {
  const source = object(raw);
  if (!source) return { ok: false, reason: "请求必须是对象" };
  const extra = Object.keys(source).filter((key) => !START_KEYS.has(key));
  if (extra.length) return { ok: false, reason: `含未知字段:${extra.join(",")}` };

  const message = requiredText(source.message, "message", maxMessageChars);
  if (!message.ok) return message;
  const value: AgentRunStartRequest = { message: message.value };

  for (const key of ["session_id", "workspace"] as const) {
    const got = optionalText(source[key], key, 200);
    if (!got.ok) return got;
    if (got.value !== undefined) value[key] = got.value;
  }
  return { ok: true, value };
}

export function acceptApproval(raw: unknown): Accepted<{ approval_id: string; choice: AgentApprovalChoice }> {
  const source = object(raw);
  if (!source) return { ok: false, reason: "请求必须是对象" };
  const extra = Object.keys(source).filter((k) => k !== "approval_id" && k !== "choice");
  if (extra.length) return { ok: false, reason: `含未知字段:${extra.join(",")}` };
  const id = String(source.approval_id ?? "");
  if (!isAgentId(id)) return { ok: false, reason: "approval_id 非法" };
  const choice = String(source.choice ?? "");
  // an always-approve value is a legitimate upstream option but
  // deliberately not permitted from the cockpit
  if (!(AGENT_APPROVAL_CHOICES as readonly string[]).includes(choice)) {
    return { ok: false, reason: `choice 必须是 ${AGENT_APPROVAL_CHOICES.join("/")} 之一` };
  }
  return { ok: true, value: { approval_id: id, choice: choice as AgentApprovalChoice } };
}

export function acceptClarify(raw: unknown): Accepted<{ clarify_id: string; response: string }> {
  const source = object(raw);
  if (!source) return { ok: false, reason: "请求必须是对象" };
  const extra = Object.keys(source).filter((k) => k !== "clarify_id" && k !== "response");
  if (extra.length) return { ok: false, reason: `含未知字段:${extra.join(",")}` };
  const id = String(source.clarify_id ?? "");
  if (!isAgentId(id)) return { ok: false, reason: "clarify_id 非法" };
  const response = requiredText(source.response, "response", 4000);
  return response.ok ? { ok: true, value: { clarify_id: id, response: response.value } } : response;
}

export function acceptMessage(raw: unknown, maxMessageChars: number): Accepted<{ message: string; mode: AgentMessageMode }> {
  const source = object(raw);
  if (!source) return { ok: false, reason: "请求必须是对象" };
  const extra = Object.keys(source).filter((k) => k !== "message" && k !== "mode");
  if (extra.length) return { ok: false, reason: `含未知字段:${extra.join(",")}` };
  const message = requiredText(source.message, "message", maxMessageChars);
  if (!message.ok) return message;
  const mode = String(source.mode ?? "steer");
  if (!(AGENT_MESSAGE_MODES as readonly string[]).includes(mode)) {
    return { ok: false, reason: `mode 必须是 ${AGENT_MESSAGE_MODES.join("/")} 之一` };
  }
  return { ok: true, value: { message: message.value, mode: mode as AgentMessageMode } };
}

/**
 * Maps the private side's error envelope to a relay error code.
 *
 * The four failure kinds must stay distinguishable: unconfigured, missing
 * key, unreachable, and the run itself failing. The frontend shows a
 * different message per code — collapsing them into one generic error
 * would send debugging in entirely the wrong direction.
 */
export function relayError(raw: unknown): { code: string; message: string } | null {
  const source = object(raw);
  if (!source || source.ok !== false) return null;
  const error = object(source.error);
  return {
    code: typeof error?.code === "string" ? error.code : "gateway-error",
    message: typeof error?.message === "string" ? error.message : "后台运行时不可用",
  };
}
