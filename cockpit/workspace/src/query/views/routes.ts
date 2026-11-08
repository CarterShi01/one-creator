/**
 * The remaining Panel product routes, ported as browser-side compositions:
 * resident automations, information, messages, schedule (cron), notebook,
 * actions catalog, intents, audit-record retry, Team tree, hands and members.
 */
import type { CronJobDetail, CronRunDetail, CronRunPage } from "@oc/contract/cron";
import type { ActionFlowDescriptor } from "@oc/contract/action-flow";
import type { Intent } from "@oc/contract/intent";
import type { MessagePage, MessageView } from "@oc/contract/message";
import type { NoteCaptureResult, NotebookReadResult } from "@oc/contract/notebook";
import type { AuditStatus, RecordAppendRequest } from "@oc/contract/receipt";
import type { McpRoleMap } from "@oc/contract/role-map";
import type { ResidentAutomation, ResidentAutomationActionResult, ResidentAutomationPage,
  ResidentConnectionsPage, ResidentRunOutput, ResidentRunPage } from "@oc/contract/resident";
import { NAV_KEYS, type NavKey } from "@oc/contract/surface";
import type { ManagedTeamTreeSnapshot, StaticTeamTreeSnapshot } from "@oc/contract/team-tree";
import { actionFlowsFor } from "./actions";
import { acceptCapture, captureToolCall } from "./capture";
import { acceptCronAction, buildCronJobDetail, buildCronRunDetail, buildCronRuns, cronActionRef,
  cronActionToolCall, isCronJobId, isCronRunFilename } from "./cron";
import { accept } from "./intents";
import { messagePage, messageView } from "./messages";
import { notebookCaptureResult, notebookReadResult } from "./notebook";
import { rejected, record, type OcReader } from "./reader";
import { acceptRecordSource, appendRecord, intentRecord } from "./records";
import { acceptResidentAutomationAction, residentActionCall, residentAutomation, residentAutomationPage,
  residentConnectionsPage, residentRunOutput, residentRunPage, validResidentRef } from "./resident";
import { hasPermission, type ViewPrincipal } from "./space";
import { readTeamTreeSnapshot } from "./team-tree";

function audit(reader: OcReader, entry: RecordAppendRequest): Promise<AuditStatus> {
  return appendRecord(entry, (path, body) => reader.post(path, body));
}

// ---- Resident automations / information -----------------------------------

export async function residentAutomations(reader: OcReader, signal?: AbortSignal): Promise<ResidentAutomationPage> {
  const [providers, automations] = await Promise.all([
    reader.get("/v1/resident/providers", signal),
    reader.get("/v1/resident/automations?limit=500", signal),
  ]);
  return residentAutomationPage(providers, automations);
}

export async function residentAutomationDetail(reader: OcReader, ref: string, signal?: AbortSignal): Promise<ResidentAutomation> {
  if (!validResidentRef(ref, "resident-automation")) throw rejected(400, "invalid_automation_ref");
  const automation = residentAutomation(await reader.get(
    `/v1/resident/automation?automation_ref=${encodeURIComponent(ref)}`, signal));
  if (!automation) throw rejected(404, "not_found");
  return automation;
}

export async function residentRuns(reader: OcReader, ref: string, signal?: AbortSignal): Promise<ResidentRunPage> {
  if (!validResidentRef(ref, "resident-automation")) throw rejected(400, "invalid_automation_ref");
  return residentRunPage(await reader.get(
    `/v1/resident/automation-runs?automation_ref=${encodeURIComponent(ref)}&limit=50`, signal), ref);
}

export async function residentRunOutputView(reader: OcReader, ref: string, outputRef = "primary", signal?: AbortSignal): Promise<ResidentRunOutput> {
  if (!validResidentRef(ref, "resident-run") || !outputRef || outputRef.length > 256) {
    throw rejected(400, "invalid_run_output_ref");
  }
  const output = residentRunOutput(await reader.get(
    `/v1/resident/automation-run-output?run_ref=${encodeURIComponent(ref)}&output_ref=${encodeURIComponent(outputRef)}&byte_budget=262144`, signal));
  if (!output) throw rejected(404, "not_found");
  return output;
}

export async function residentConnections(reader: OcReader, signal?: AbortSignal): Promise<ResidentConnectionsPage> {
  const [providers, connections] = await Promise.all([
    reader.get("/v1/resident/providers", signal),
    reader.get("/v1/resident/connections?limit=500", signal),
  ]);
  return residentConnectionsPage(providers, connections);
}

function idempotencyKey(prefix: string): string {
  const bytes = globalThis.crypto.getRandomValues(new Uint8Array(8));
  return `${prefix}-${Date.now()}-${Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("")}`;
}

export async function residentAutomationAction(reader: OcReader, body: unknown): Promise<ResidentAutomationActionResult> {
  const checked = acceptResidentAutomationAction(body);
  if (!checked.ok) throw rejected(400, "invalid_resident_automation_action", checked.reason);
  const call = residentActionCall(checked.value, idempotencyKey("cockpit-resident"));
  const raw = record(await reader.post(call.path, call.body));
  if (raw.ok === false) {
    const detail = raw.error != null && typeof raw.error === "object" && !Array.isArray(raw.error)
      ? String((raw.error as Record<string, unknown>).message ?? (raw.error as Record<string, unknown>).code ?? "Resident Provider rejected the action")
      : "Resident Provider rejected the action";
    throw rejected(422, "rejected_by_resident_provider", detail);
  }
  const projected = residentAutomation(raw);
  const automationRef = projected?.ref
    ?? (typeof raw.automation_ref === "string" ? raw.automation_ref : call.targetRef);
  if (!validResidentRef(automationRef, "resident-automation")) {
    throw rejected(502, "resident_action_missing_automation_ref");
  }
  const status = await audit(reader, {
    receipt_id: `resident:${checked.value.action}:${Date.now()}`,
    type: "change",
    timestamp: new Date().toISOString(),
    actor: "cockpit",
    target_refs: [automationRef],
    outcome: "applied",
    evidence_refs: ["oc-app://resident"],
  });
  return {
    ok: true,
    state: typeof raw.state === "string" ? raw.state : null,
    automation_ref: automationRef,
    ...(projected ? { automation: projected } : {}),
    audit: status,
  } as ResidentAutomationActionResult;
}

export function processInformationEvent(reader: OcReader, principal: ViewPrincipal, eventId: string): Promise<unknown> {
  if (!hasPermission(principal, "information.manage")) {
    throw rejected(403, "permission_required", "information.manage");
  }
  return reader.post("/v1/information/process", { event_id: String(eventId ?? "") });
}

// ---- Messages ---------------------------------------------------------------

const MESSAGE_ID = /^msg_[0-9a-f]{24}$/;
const MESSAGE_QUERY = new Set(["state", "kind", "priority", "cursor", "limit", "include_snoozed"]);

export async function messages(reader: OcReader, query: Readonly<Record<string, string>>, signal?: AbortSignal): Promise<MessagePage> {
  if (Object.keys(query).some((key) => !MESSAGE_QUERY.has(key))) throw rejected(400, "invalid_message_query");
  const search = new URLSearchParams(query).toString();
  return messagePage(await reader.get(`/v1/messages${search ? `?${search}` : ""}`, signal));
}

export async function message(reader: OcReader, id: string, signal?: AbortSignal): Promise<MessageView> {
  if (!MESSAGE_ID.test(id)) throw rejected(404, "not_found");
  return messageView(await reader.get(`/v1/messages/${id}`, signal));
}

export async function messageCommand(
  reader: OcReader,
  id: string,
  operation: "read" | "snooze" | "acknowledge",
  body: Record<string, unknown>,
): Promise<MessageView> {
  if (!MESSAGE_ID.test(id)) throw rejected(404, "not_found");
  const required = ["expected_revision", "idempotency_key"];
  const allowed = new Set([...required, ...(operation === "snooze" ? ["until"] : [])]);
  if (required.some((key) => !(key in body)) || Object.keys(body).some((key) => !allowed.has(key))) {
    throw rejected(400, "invalid_message_command");
  }
  return messageView(await reader.post(`/v1/messages/${id}/${operation}`, body));
}

// ---- Schedule (cron) ---------------------------------------------------------

/** Panel `scheduleTool`: Schedule failures become `{ok:false,error}` rather than throws. */
export async function scheduleTool(reader: OcReader, principal: ViewPrincipal, operation: string, args: Record<string, unknown>): Promise<Record<string, unknown>> {
  if (!hasPermission(principal, "schedule.manage")) return { ok: false, error: { code: "permission-required", message: "schedule.manage" } };
  try {
    const reads = new Set(["list", "get", "runs", "output"]);
    if (reads.has(operation)) {
      const query = new URLSearchParams(Object.entries(args).filter(([, value]) => value != null)
        .map(([key, value]): [string, string] => [key, String(value)]));
      return await reader.get(`/v1/schedule/${operation}${query.size ? `?${query}` : ""}`) as Record<string, unknown>;
    }
    return await reader.post(`/v1/schedule/${operation}`, args) as Record<string, unknown>;
  } catch (error) {
    const status = (error as Error & { status?: number }).status;
    if (status === 0) throw error;
    return { ok: false, error: { code: status === 404 ? "not-found" : "schedule-rejected", message: String((error as Error).message) } };
  }
}

function requireSchedule(principal: ViewPrincipal): void {
  if (!hasPermission(principal, "schedule.manage")) throw rejected(403, "permission_required", "schedule.manage");
}

export async function cronJob(reader: OcReader, principal: ViewPrincipal, jobId: string): Promise<CronJobDetail> {
  if (!isCronJobId(jobId)) throw rejected(400, "invalid_job_id");
  requireSchedule(principal);
  const detail = buildCronJobDetail(await scheduleTool(reader, principal, "get", { job_id: jobId }));
  if (!detail || detail.id !== jobId) throw rejected(404, "not_found");
  return detail;
}

export async function cronRuns(reader: OcReader, principal: ViewPrincipal, jobId: string, offset = 0, limit = 50): Promise<CronRunPage> {
  if (!isCronJobId(jobId)) throw rejected(400, "invalid_job_id");
  if (!Number.isFinite(offset) || !Number.isFinite(limit)) throw rejected(400, "invalid_paging");
  requireSchedule(principal);
  const page = buildCronRuns(await scheduleTool(reader, principal, "runs", {
    job_id: jobId,
    offset: Math.max(0, Math.trunc(offset)),
    limit: Math.min(500, Math.max(1, Math.trunc(limit))),
  }));
  if (!page) throw rejected(404, "not_found");
  return page;
}

export async function cronRun(reader: OcReader, principal: ViewPrincipal, jobId: string, filename: string): Promise<CronRunDetail> {
  if (!isCronJobId(jobId)) throw rejected(400, "invalid_job_id");
  if (!isCronRunFilename(filename)) throw rejected(400, "invalid_filename");
  requireSchedule(principal);
  const detail = buildCronRunDetail(await scheduleTool(reader, principal, "output", { job_id: jobId, filename }));
  if (!detail) throw rejected(404, "not_found");
  return detail;
}

const SCHEDULE_OPERATION: Record<string, string> = {
  cron_create: "create", cron_update: "update", cron_delete: "delete",
  cron_pause: "pause", cron_resume: "resume", cron_run_now: "run",
};

export async function cronAction(reader: OcReader, principal: ViewPrincipal, body: unknown): Promise<{
  readonly ok: true; readonly status: string | null; readonly job: unknown; readonly audit: AuditStatus;
}> {
  const checked = acceptCronAction(body);
  if (!checked.ok) throw rejected(400, "invalid_cron_action", checked.reason);
  requireSchedule(principal);
  const call = cronActionToolCall(checked.value);
  const response = await scheduleTool(reader, principal, SCHEDULE_OPERATION[call.tool] ?? "", call.args);
  if (response.ok !== true) {
    const detail = (response.error as Record<string, unknown> | undefined)?.message;
    throw rejected(422, "rejected_by_authority", typeof detail === "string" ? detail : "定时任务权威拒绝了这次动作");
  }
  const ref = cronActionRef(checked.value);
  const status = await audit(reader, {
    receipt_id: `cron:${checked.value.action}:${ref.slice("cron://".length)}:${Date.now()}`,
    type: "change",
    timestamp: new Date().toISOString(),
    actor: "cockpit",
    target_refs: [ref],
    outcome: "applied",
    evidence_refs: [ref],
  });
  // run_now answers status:"running", which the caller polls; others return the job.
  return { ok: true, status: typeof response.status === "string" ? response.status : null, job: response.job ?? null, audit: status };
}

// ---- Notebook ---------------------------------------------------------------

export async function notebookNote(reader: OcReader, rawPath: string, signal?: AbortSignal): Promise<NotebookReadResult> {
  const rel = rawPath.trim();
  if (!rel || rel.startsWith("/") || rel.includes("..") || rel.includes("\0")) {
    throw rejected(400, "invalid_path", "path 必须是 notebook 内的相对路径");
  }
  const result = notebookReadResult(await reader.get(
    `/v1/notebook/read?ref=${encodeURIComponent(rel)}&byte_budget=20000`, signal));
  if (!result) throw rejected(404, "not_found", "读不到这一篇");
  return result;
}

export async function notebookCapture(reader: OcReader, principal: ViewPrincipal, body: unknown): Promise<NoteCaptureResult> {
  const checked = acceptCapture(body, principal);
  if (!checked.ok) throw rejected(400, "invalid_capture", checked.reason);
  const call = captureToolCall(checked.value);
  let raw: unknown;
  try {
    raw = await reader.post("/v1/notebook/captures", call.args);
  } catch (error) {
    if ((error as { status?: unknown }).status === 0) throw error;
    throw rejected(422, "rejected_by_authority", error instanceof Error ? error.message : String(error));
  }
  const result = notebookCaptureResult(raw);
  if (!result) throw rejected(422, "rejected_by_authority", "笔记权威拒绝了这次写入");
  const ref = result.ref;
  // Once persisted it must leave a trace; an audit failure never rewrites the result.
  const status = await audit(reader, {
    receipt_id: `notebook:${checked.value.note_kind}:${Date.now()}`,
    type: "change",
    timestamp: new Date().toISOString(),
    actor: "cockpit",
    target_refs: [ref],
    outcome: "applied",
    evidence_refs: checked.value.source_ref ? [ref, checked.value.source_ref] : [ref],
  });
  return {
    ok: true,
    note_kind: checked.value.note_kind,
    relpath: result.relpath,
    bytes: typeof result.bytes === "number" ? result.bytes : checked.value.body.length,
    ref,
    audit: status,
  } as NoteCaptureResult;
}

// ---- Action catalog -----------------------------------------------------------

/** The build-time closed action catalog (formerly `GET /api/actions`). */
export function actionCatalog(principal: ViewPrincipal, view: string | null): { readonly flows: ActionFlowDescriptor[] } {
  const selected = (NAV_KEYS as readonly string[]).includes(view ?? "") ? view as NavKey : null;
  const audience = principal.kind === "founder" ? "founder" : "partner";
  return { flows: actionFlowsFor(audience, selected) };
}

// ---- Intents and audit-record retry ---------------------------------------------

function applyIntent(reader: OcReader, intent: Intent): Promise<unknown> {
  // A deliberate submission is the human confirmation boundary; every target
  // below has a native OC App authority.
  if (intent.target === "resource") {
    return reader.post("/v1/project-resources/append", {
      subject_ref: `project://${intent.slug}`,
      destination: intent.destination ?? "resources/notes.md",
      body: intent.content, title: intent.title,
    });
  }
  if (intent.target === "team") {
    return reader.post("/v1/team/drafts", {
      kind: intent.scope === "role" ? "role_candidate" : "scope_change",
      title: intent.title ?? `${intent.scope}:${intent.slug}`,
      reason: "cockpit 提交的 team 声明变更;按新架构先进入候选审批队列。",
      effect: "批准后经 team_upsert 写入 Team/Capability 声明源并运行 validate_roster。",
      name: intent.slug,
      target_scope: intent.scope,
      body: intent.content,
      project: "one-creator",
    });
  }
  throw new Error(`unsupported native intent target: ${intent.target}`);
}

function evidenceFor(intent: Intent): { label: string; href: string }[] {
  const slug = intent.slug ?? "unknown";
  if (intent.target === "resource") return [{ label: `${slug} 项目资源`, href: `project://${slug}/context/${intent.destination ?? "resources/notes.md"}` }];
  if (intent.target === "project") return [{ label: `${slug} 项目`, href: `project://${slug}` }];
  const href = intent.scope === "role"
    ? "repo://one-creator/oc_app/capabilities/team/profiles"
    : "repo://one-creator/capability/core/catalog.yaml";
  return [{ label: `${slug} 团队声明`, href }];
}

/** Formerly `POST /api/intent`. */
export async function submitIntent(reader: OcReader, body: Record<string, unknown>): Promise<{
  readonly id: string; readonly state: "submitted" | "applied"; readonly result: unknown; readonly audit: AuditStatus;
}> {
  const checked = accept(body);
  if (!checked.ok) throw rejected(400, "rejected", checked.reason);
  if (checked.intent.target === "project") {
    throw rejected(409, "agent_only_project_creation", "Project 必须由 Agent 在目标机器确认并绑定目录后创建。");
  }
  const source = acceptRecordSource(body.source_ref);
  if (!source.ok) throw rejected(400, "bad_source_ref", source.reason);
  if (source.ref && checked.intent.target !== "resource") {
    throw rejected(400, "bad_source_ref", "source_ref 只用于 Project Resource 候选");
  }
  let out: unknown;
  try {
    out = await applyIntent(reader, checked.intent);
  } catch (error) {
    if ((error as { status?: unknown }).status === 0) throw error;
    throw rejected(422, "rejected_by_authority", (error as Error).message);
  }
  const evidence = [...evidenceFor(checked.intent), ...(source.ref ? [{ label: source.ref, href: source.ref }] : [])];
  const status = await audit(reader, intentRecord(checked.intent, evidence));
  return { id: checked.intent.id, state: checked.intent.target === "team" ? "submitted" : "applied", result: out, audit: status };
}

/**
 * Formerly `POST /api/records/retry`. Retrying is re-posting the same record
 * to `/v1/receipts` with the caller's own credential; the HMAC retry token of
 * the Panel process is gone because no intermediary writes on the user's behalf.
 */
export function retryRecord(reader: OcReader, entry: RecordAppendRequest): Promise<AuditStatus> {
  return audit(reader, entry);
}

// ---- Team tree ----------------------------------------------------------------

/** Formerly `GET /api/team/tree`; the static RoleMap now comes from `/v1/system/role-map`. */
export function teamTree(reader: OcReader, actorId: string, signal?: AbortSignal): Promise<StaticTeamTreeSnapshot | ManagedTeamTreeSnapshot> {
  return readTeamTreeSnapshot(
    async () => {
      const roleMap = await reader.get("/v1/system/role-map", signal);
      if (roleMap == null) throw new Error("Role map unavailable");
      return roleMap as McpRoleMap;
    },
    (path) => reader.get(path, signal),
    actorId,
  );
}

// ---- Hands (legacy OC API credentials) ----------------------------------------

export interface HandRecord {
  readonly label: string; readonly engine: string; readonly issued_at: string | null;
  readonly last_seen: string | null; readonly revoked: boolean;
}

export async function hands(reader: OcReader): Promise<{ hands: HandRecord[] }> {
  try {
    const out = await reader.account("/v1/account/hands", "GET");
    return { hands: (out.hands ?? []) as HandRecord[] };
  } catch (error) {
    if ((error as { status?: unknown }).status === 0) throw error;
    throw rejected(502, "hands_unavailable");
  }
}

/** The install command is built from the OC origin the user is talking to. */
export function handInstallCommand(origin: string, token: string): string {
  const base = origin.replace(/\/+$/, "");
  return base
    ? `curl -fsSL ${base}/oc | OC_TOKEN=${token} sh`
    : `OC_TOKEN=${token} sh -c 'curl -fsSL <你的座舱地址>/oc | sh'`;
}

export async function issueHand(reader: OcReader, origin: string, label: string, engine: string): Promise<{
  ok: true; label: string; engine: string; install_command: string; token_shown_once: true;
}> {
  const out = await reader.account("/v1/account/hands", "POST", { label: String(label ?? ""), engine: String(engine || "cc") });
  if (out?.ok !== true || typeof out.token !== "string") {
    throw rejected(400, String(out?.error ?? "hand_issue_failed"));
  }
  return {
    ok: true,
    label: String(out.label ?? ""),
    engine: String(out.engine ?? ""),
    // The plaintext token appears in this one response only.
    install_command: handInstallCommand(origin, out.token),
    token_shown_once: true,
  };
}

const HAND_LABEL = /^[A-Za-z0-9][A-Za-z0-9._-]{0,47}$/;

export async function revokeHand(reader: OcReader, label: string): Promise<{ ok: true; note: string }> {
  if (!HAND_LABEL.test(label)) throw rejected(404, "not_found");
  const out = await reader.account(`/v1/account/hands/${label}`, "DELETE");
  // Revoking someone else's machine and "no such machine" are the same not_found.
  if (out?.ok !== true) throw rejected(404, "not_found");
  return { ok: true, note: "已撤销;公网网关最多 60 秒后完全失效。" };
}

// ---- Members ------------------------------------------------------------------

export async function membersPage<T>(reader: OcReader): Promise<T> {
  const [accounts, catalog] = await Promise.all([
    reader.account("/v1/account/accounts", "GET"),
    reader.account("/v1/account/permission-catalog", "GET"),
  ]);
  return {
    ok: true,
    tenant_id: typeof accounts.tenant_id === "string" ? accounts.tenant_id : null,
    users: Array.isArray(accounts.users) ? accounts.users : [],
    catalog: catalog.catalog ?? null,
  } as T;
}

export const MEMBER_COMMANDS = {
  invite: "/v1/account/accounts/identity-invite",
  status: "/v1/account/accounts/status",
  "revoke-sessions": "/v1/account/accounts/revoke-sessions",
  permissions: "/v1/account/accounts/permissions",
  role: "/v1/account/accounts/role",
  "credentials/revoke": "/v1/account/accounts/credentials/revoke",
} as const;

export function memberCommand<T>(reader: OcReader, command: keyof typeof MEMBER_COMMANDS, body: Record<string, unknown>): Promise<T> {
  return reader.account(MEMBER_COMMANDS[command], "POST", body) as Promise<T>;
}

const USER_ID = /^[a-z0-9][a-z0-9-]{1,31}$/;

export function memberCredentials<T>(reader: OcReader, userId: string): Promise<T> {
  if (!USER_ID.test(userId)) throw rejected(400, "invalid_user_id");
  return reader.account(`/v1/account/accounts/credentials?user_id=${encodeURIComponent(userId)}`, "GET") as Promise<T>;
}

const PROJECT_ACCESS = /^[a-z0-9][a-z0-9._-]{0,62}$/;

export function projectAccess<T>(reader: OcReader, projectId: string, method: "GET" | "POST" | "DELETE", body?: Record<string, unknown>): Promise<T> {
  if (!PROJECT_ACCESS.test(projectId)) throw rejected(404, "not_found");
  return reader.account(`/v1/account/project-access/${projectId}/members`, method, body) as Promise<T>;
}
