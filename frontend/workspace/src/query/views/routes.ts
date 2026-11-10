/**
 * The remaining Panel product routes, ported as browser-side compositions:
 * resident automations (read-only records), information, messages,
 * actions catalog, intents, audit-record retry, Team tree, hands and members.
 */
import type { ActionFlowDescriptor } from "@oc/contract/action-flow";
import type { Intent } from "@oc/contract/intent";
import type { MessagePage, MessageView } from "@oc/contract/message";
import type { AuditStatus, RecordAppendRequest } from "@oc/contract/receipt";
import type { ResidentAutomation, ResidentAutomationPage,
  ResidentConnectionsPage, ResidentRunOutput, ResidentRunPage } from "@oc/contract/resident";
import { NAV_KEYS, type NavKey } from "@oc/contract/surface";
import type { ManagedTeamTreeSnapshot } from "@oc/contract/team-tree";
import { actionFlowsFor } from "./actions";
import { accept } from "./intents";
import { messagePage, messageView } from "./messages";
import { rejected, type OcReader } from "./reader";
import { acceptRecordSource, appendRecord, intentRecord } from "./records";
import { residentAutomation, residentAutomationPage,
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

/** Formerly `GET /api/team/tree`: the accepted managed Team view, the only Team authority. */
export function teamTree(reader: OcReader, actorId: string, signal?: AbortSignal): Promise<ManagedTeamTreeSnapshot> {
  return readTeamTreeSnapshot((path) => reader.get(path, signal), actorId);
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
