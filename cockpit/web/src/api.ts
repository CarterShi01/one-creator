import type { CockpitSnapshot } from "./types";
import type { AuditStatus } from "../../contract/receipt";
import type {
  ProjectCreateRequest,
  ProjectCreateResponse,
} from "../../contract/creation";
import type { WorkItemCreateRequest, WorkItemCreateResponse } from "../../contract/work-item";
import type {
  BoardActionRequest,
  BoardActionResult,
  BoardCardBrief,
  BoardCardDetail,
} from "../../contract/board";
import type {
  CronActionRequest,
  CronJobDetail,
  CronRunDetail,
  CronRunPage,
} from "../../contract/cron";
import type {
  AgentApprovalChoice,
  AgentMessageMode,
  AgentRun,
  AgentRunStartRequest,
} from "../../contract/agent";
import { ACTION_FLOW_CATALOG, type ActionFlowDescriptor } from "../../contract/action-flow";
import type { NoteCaptureRequest, NoteCaptureResult } from "../../contract/notebook";
import type { SessionAnchor, SessionDetail, SessionGroup } from "../../contract/session";

/**
 * The `/api` client: the sole channel between the frontend and the public
 * panel service.
 *
 * The frontend never holds truth: writes go through private-side authoritative
 * tools, and Records retry must carry exact metadata the panel has already
 * signed.
 */

const BASE = import.meta.env.VITE_OC_API_BASE ?? "";

/**
 * Offline development. It belongs here rather than in any component: whether
 * to touch the backend is this module's job, and scattering the check would
 * produce a half-offline state where something still requests over the
 * network.
 */
export const OFFLINE = import.meta.env.VITE_OC_OFFLINE === "1";
/** Manual debug of the real production mode. Controls only visible warnings,
 never data fetching or permission. */
export const LIVE_DEBUG = import.meta.env.VITE_OC_LIVE === "1";

/**
 * The broadcast for a dropped session. A session is a server-issued HttpOnly
 * cookie, and the frontend cannot see when it expires — only a 401 reveals
 * it. So no inference like "time remaining" that could drift from the truth;
 * a 401 is taken as fact and drives the login page directly.
 */
export const UNAUTHORIZED_EVENT = "oc:unauthorized";

export class ApiError extends Error {
  // explicit fields rather than constructor parameter properties: types must be
  // purely erasable
  status: number;
  detail?: unknown;

  constructor(status: number, message: string, detail?: unknown) {
    super(message);
    this.status = status;
    this.detail = detail;
  }
}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${BASE}${path}`, {
      ...init,
      // a session is an HttpOnly cookie; not sending credentials is the same as
      // not being logged in. Written explicitly, not relying on a default.
      credentials: "same-origin",
      headers: { "content-type": "application/json", ...init?.headers },
    });
  } catch (e) {
    // offline or the service is down: give a readable reason rather than
    // leaving the caller with just "Failed to fetch"
    throw new ApiError(0, "连不上面板服务", e instanceof Error ? e.message : String(e));
  }

  const body = await res.json().catch(() => ({}));
  if (!res.ok) {
    // only a protected call being refused counts as a dropped session:
    // login's own 401 means a wrong password, and broadcasting it would only
    // reset the login page on itself; the probe endpoint's 401 can only mean
    // this port is not the panel service at all, and treating it as an
    // expired session would drop the user back onto a login page that logging
    // in cannot fix
    if (res.status === 401 && path !== "/api/login" && path !== "/api/me") {
      window.dispatchEvent(new Event(UNAUTHORIZED_EVENT));
    }
    const b = body as { error?: string; detail?: string };
    throw new ApiError(res.status, b.error ?? `HTTP ${res.status}`, b.detail ?? body);
  }
  return body as T;
}

/** Current admission state. `login_required=false` means this machine has
 login off entirely — local dev, token-only admission, or bypass on. */
export interface Me {
  login_required: boolean;
  authed: boolean;
  user: string | null;
  /** True means the top bar carries a badge; a no-login state must stay
  visible on screen. */
  bypass?: boolean;
  principal: PrincipalInfo | null;
}

export type PrincipalInfo =
  | { kind: "founder"; id: string }
  | { kind: "partner"; id: string };

export function fetchMe(): Promise<Me> {
  return call<Me>("/api/me");
}

export function login(user: string, password: string): Promise<{ ok: true; user: string | null; principal: PrincipalInfo }> {
  return call("/api/login", { method: "POST", body: JSON.stringify({ user, password }) });
}

export function logout(): Promise<{ ok: true }> {
  return call("/api/logout", { method: "POST" });
}

/**
 * Activate with an invite code and set a password.
 *
 * Kept parallel to login rather than a branch of it: someone activating has
 * no identity yet, while someone logging in is proving an existing one. Their
 * failure modes differ too — a bad/expired/used code, versus a wrong username
 * or password.
 */
export function activate(
  code: string,
  password: string,
): Promise<{ ok: true; user: string; principal: PrincipalInfo }> {
  return call("/api/activate", { method: "POST", body: JSON.stringify({ code, password }) });
}

/** One onboarded machine. Never carries token material. */
export interface HandRecord {
  label: string;
  engine: string;
  issued_at: string | null;
  last_seen: string | null;
  revoked: boolean;
}

export function fetchHands(): Promise<{ hands: HandRecord[] }> {
  return call("/api/hands");
}

/**
 * Issue a new machine.
 *
 * The returned `install_command` embeds a token shown exactly once, not even
 * reproducible by the private side afterward. The frontend must have the user
 * copy it now; closing the dialog means issuing a new one, which invalidates
 * the old.
 */
export function issueHand(
  label: string,
  engine: string,
): Promise<{ ok: true; label: string; engine: string; install_command: string; token_shown_once: true }> {
  return call("/api/hands", { method: "POST", body: JSON.stringify({ label, engine }) });
}

export function revokeHand(label: string): Promise<{ ok: true; note: string }> {
  return call(`/api/hands/${encodeURIComponent(label)}`, { method: "DELETE" });
}

export function fetchCockpit(refresh = false): Promise<CockpitSnapshot> {
  return call<CockpitSnapshot>(`/api/cockpit${refresh ? "?refresh=1" : ""}`);
}

export async function fetchBoardCard(board: string, cardId: string): Promise<BoardCardDetail> {
  const path = `/api/board/card/${encodeURIComponent(cardId)}?board=${encodeURIComponent(board)}`;
  if (OFFLINE) {
    const mocked = await fetch(path, { credentials: "same-origin" })
      .then((res) => (res.ok ? res.json() as Promise<BoardCardDetail> : null))
      .catch(() => null);
    if (mocked) return mocked;
    return offlineBoardCardDetail(board, cardId);
  }
  return call<BoardCardDetail>(path);
}

async function offlineBoardCardDetail(board: string, cardId: string): Promise<BoardCardDetail> {
  const { fixture } = await import("./fixture");
  const candidates: BoardCardBrief[] = [];
  for (const item of fixture.boards_detail ?? []) {
    candidates.push(...(Object.values(item.columns).flat() as BoardCardBrief[]));
  }
  for (const item of fixture.board_graphs ?? []) candidates.push(...item.cards);

  const card = candidates.find((item) => item.id === cardId);
  if (!card) throw new ApiError(404, "not_found", { board, cardId });
  return {
    id: card.id,
    title: card.title,
    assignee: card.assignee,
    status: card.status,
    run_id: card.run_id,
    lease: card.lease,
    body: "离线 fixture 只保存 metadata；这里用可读占位正文验证抽屉交互。",
    result: null,
    parents: [],
    comments: [],
    attachments: [],
  };
}

export function applyBoardAction(request: BoardActionRequest): Promise<BoardActionResult> {
  return call<BoardActionResult>("/api/board/action", {
    method: "POST",
    body: JSON.stringify(request),
  });
}

// ── Scheduled jobs: read on demand plus write actions ─────────────────────
// The list is not here — it is in the snapshot. One data source, one exit.

export function fetchCronJob(jobId: string): Promise<CronJobDetail> {
  return call<CronJobDetail>(`/api/cron/job/${encodeURIComponent(jobId)}`);
}

export function fetchCronRuns(jobId: string, offset = 0, limit = 50): Promise<CronRunPage> {
  return call<CronRunPage>(
    `/api/cron/job/${encodeURIComponent(jobId)}/runs?offset=${offset}&limit=${limit}`,
  );
}

export function fetchCronRunOutput(jobId: string, filename: string): Promise<CronRunDetail> {
  return call<CronRunDetail>(
    `/api/cron/job/${encodeURIComponent(jobId)}/run/${encodeURIComponent(filename)}`,
  );
}

export interface CronActionResult {
  ok: true;
  /** `"running"` appears only for `cron.run`; the frontend polls on it. */
  status: string | null;
  job: unknown;
  audit?: AuditStatus;
}

export function applyCronAction(request: CronActionRequest): Promise<CronActionResult> {
  return call<CronActionResult>("/api/cron/action", {
    method: "POST",
    body: JSON.stringify(request),
  });
}

// ── The agent relay ────────────────────────────────────────────────────────
// The cockpit only navigates and explains; everything else routes through
// here to background Hermes.

export function startAgentRun(request: AgentRunStartRequest): Promise<AgentRun> {
  return call<AgentRun>("/api/agent/runs", { method: "POST", body: JSON.stringify(request) });
}

export function fetchAgentRun(runId: string): Promise<AgentRun> {
  return call<AgentRun>(`/api/agent/runs/${encodeURIComponent(runId)}`);
}

export function cancelAgentRun(runId: string): Promise<{ ok: true }> {
  return call(`/api/agent/runs/${encodeURIComponent(runId)}/cancel`, { method: "POST" });
}

export function approveAgentRun(
  runId: string, approvalId: string, choice: AgentApprovalChoice,
): Promise<{ ok: true }> {
  return call(`/api/agent/runs/${encodeURIComponent(runId)}/approval`, {
    method: "POST",
    body: JSON.stringify({ approval_id: approvalId, choice }),
  });
}

export function clarifyAgentRun(
  runId: string, clarifyId: string, response: string,
): Promise<{ ok: true }> {
  return call(`/api/agent/runs/${encodeURIComponent(runId)}/clarify`, {
    method: "POST",
    body: JSON.stringify({ clarify_id: clarifyId, response }),
  });
}

export function messageAgentRun(
  runId: string, message: string, mode: AgentMessageMode,
): Promise<{ ok: true }> {
  return call(`/api/agent/runs/${encodeURIComponent(runId)}/message`, {
    method: "POST",
    body: JSON.stringify({ message, mode }),
  });
}

/**
 * The event stream URL, consumed via EventSource so the same-origin cookie is
 * sent automatically. `cursor` resumes a dropped connection with the last
 * received value rather than replaying from the start.
 */
export function agentEventsUrl(runId: string, cursor: string | null): string {
  const query = cursor ? `?cursor=${encodeURIComponent(cursor)}` : "";
  return `${BASE}/api/agent/runs/${encodeURIComponent(runId)}/events${query}`;
}

// the five client functions for the retired bot-runs path are removed; only
// the agent relay path remains between the cockpit and the background

export function createWorkItem(draft: WorkItemCreateRequest): Promise<WorkItemCreateResponse> {
  return call<WorkItemCreateResponse>("/api/work-items", {
    method: "POST",
    body: JSON.stringify(draft),
  });
}

export function createProject(draft: ProjectCreateRequest): Promise<ProjectCreateResponse> {
  return call<ProjectCreateResponse>("/api/projects", {
    method: "POST",
    body: JSON.stringify(draft),
  });
}

export function retryRecord(audit: Extract<AuditStatus, { state: "pending" }>): Promise<AuditStatus> {
  return call<AuditStatus>("/api/records/retry", {
    method: "POST",
    body: JSON.stringify({ record: audit.record, retry_token: audit.retry_token }),
  });
}

/**
 * The action plane. The catalog is a closed set compiled on the private side;
 * the frontend only renders, never invents an entry. `view` only affects sort
 * order (affinity view pinned first), never visibility — that is filtered by
 * principal on the panel side.
 */
export function fetchActionFlows(view?: string): Promise<{
  flows: ActionFlowDescriptor[];
  hermes_runtime_available: boolean;
}> {
  // offline development reads the contract's closed set directly — the catalog
  // is build-time static and needs no network. No audience filtering here on
  // purpose: offline there is only a virtual founder, and filtering would hide
  // actions that need verifying.
  if (OFFLINE) {
    return Promise.resolve({
      flows: [...ACTION_FLOW_CATALOG],
      hermes_runtime_available: false,
    });
  }
  const query = view ? `?view=${encodeURIComponent(view)}` : "";
  return call(`/api/actions${query}`);
}

/**
 * Capture a thought or surface a conclusion.
 *
 * No filename/path field in the request, deliberately: the destination is
 * always generated on the private side from a timestamp — path traversal here
 * has been a real incident before.
 */
/**
 * Read the raw text of one note.
 *
 * The body is never in the snapshot; the index comes from the snapshot, and
 * this endpoint is hit only when a person explicitly opens one entry.
 *
 * The server rejects a partner outright — the frontend not offering an entry
 * point is only cosmetic, the boundary is server-side.
 *
 * The return shape is `{file, content}`, the native shape of the underlying
 * tool, not `{text}`. Over `limit`, `content` carries a trailing truncation
 * marker, cut by the authority; the frontend never truncates a second time.
 */
export function readNote(path: string): Promise<{ file?: string; content?: string }> {
  return call(`/api/notebook/read?path=${encodeURIComponent(path)}`);
}

export function captureNote(request: NoteCaptureRequest): Promise<
  NoteCaptureResult & { audit?: AuditStatus }
> {
  return call("/api/notebook/capture", {
    method: "POST",
    body: JSON.stringify(request),
  });
}

/**
 * L2 sessions. Only the index and each turn's question text; answer bodies
 * still live in the run, with a TTL.
 *
 * The list groups by anchor: a long-lived conversation is always about some
 * object, and attaching it there is how it gets found again. Unattached
 * conversations fall into a final group — the familiar flat list, which is a
 * fallback, not the main view. Do not copy that flat list as the design;
 * it is a compromise, not a strength.
 */
export function fetchSessionGroups(): Promise<{ groups: SessionGroup[] }> {
  // offline development has no panel, where the session index lives; an empty
  // group is returned rather than fabricating entries
  if (OFFLINE) return Promise.resolve({ groups: [] });
  return call("/api/sessions");
}

export function createSession(anchor?: SessionAnchor): Promise<{ session: SessionDetail }> {
  return call("/api/sessions", {
    method: "POST",
    body: JSON.stringify(anchor ? { anchor } : {}),
  });
}

export function fetchSession(id: string): Promise<{ session: SessionDetail }> {
  return call(`/api/sessions/${encodeURIComponent(id)}`);
}

export function appendSessionTurn(
  id: string,
  turn: { question: string; run_id: string; flow_id?: string },
): Promise<{ session: SessionDetail }> {
  return call(`/api/sessions/${encodeURIComponent(id)}/turns`, {
    method: "POST",
    body: JSON.stringify(turn),
  });
}

export function deleteSession(id: string): Promise<{ ok: true }> {
  return call(`/api/sessions/${encodeURIComponent(id)}`, { method: "DELETE" });
}

/**
 * An intent draft, whose shape is decided by the private side, not the
 * frontend. Mirrored in the intent contract; align on the private side before
 * changing a field.
 */
export interface IntentDraft {
  target: "team" | "memory" | "project";
  /** The proposal body (≤20000 chars). memory persists through memory_write;
  project lands in description; team edits a declaration. */
  content: string;
  /** The project slug, required for memory/project; team fills a resource or
  role name. */
  slug?: string;
  title?: string;
  /** project only: category (os|venture|knowledge|growth|ops|lab). */
  category?: string;
  /** project/team optional: division, whose domain is defined by team's labels. */
  division?: string;
  /** project only: the single owning area. */
  area?: string;
  /** project only: the active goals it serves; an empty array means a
  maintenance project. */
  goals?: string[];
  /** team required: resource | role, deciding which declaration changes. */
  scope?: "resource" | "role";
  /** memory candidate provenance; panel only accepts a stable records:// receipt ref. */
  source_ref?: string;
}

/**
 * Writes are synchronous: a call goes through the tunnel to a private-side
 * tool directly, and the response means it has already persisted. Success
 * returns `state: "applied"` with the tool's own result; a private-side gate
 * rejection returns 422 with the private side's real reason; an unreachable
 * private side returns 503, never pretending to have accepted into a queue
 * nobody replays.
 *
 * `"submitted"` stays in the type only for compatibility with old intent
 * records in historical snapshots; the new path never produces it.
 */
export function submitIntent(
  draft: IntentDraft,
): Promise<{ id: string; state: "applied" | "submitted"; result?: unknown; audit?: AuditStatus }> {
  return call("/api/intent", { method: "POST", body: JSON.stringify(draft) });
}

export function decideTeamDraft(
  draftId: string,
  decision: "approve" | "dismiss" | "revise",
  note?: string,
): Promise<{ draft_id: string; decision: string; result?: unknown }> {
  return call(`/api/team/drafts/${encodeURIComponent(draftId)}/decision`, {
    method: "POST",
    body: JSON.stringify({ decision, note }),
  });
}
