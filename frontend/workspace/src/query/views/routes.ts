/**
 * The remaining Panel product routes, ported as browser-side compositions:
 * resident automations (read-only records), information, messages,
 * actions catalog, audit-record retry, Team tree, allowed access and members.
 */
import type { ActionFlowDescriptor } from "@oc/contract/action-flow";
import type { MessagePage, MessageView } from "@oc/contract/message";
import type { AuditStatus, RecordAppendRequest } from "@oc/contract/receipt";
import type { ResidentAutomation, ResidentAutomationPage,
  ResidentConnectionsPage, ResidentRunOutput, ResidentRunPage } from "@oc/contract/resident";
import { NAV_KEYS, type NavKey } from "@oc/contract/surface";
import type { ManagedTeamTreeSnapshot } from "@oc/contract/team-tree";
import { actionFlowsFor } from "./actions";
import { messagePage, messageView } from "./messages";
import { rejected, type OcReader } from "./reader";
import { appendRecord } from "./records";
import { residentAutomation, residentAutomationPage,
  residentConnectionsPage, residentRunOutput, residentRunPage, validResidentRef } from "./resident";
import type { ViewPrincipal } from "./space";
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

// ---- Audit-record retry ----------------------------------------------------------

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

// ---- Allowed access (Agent › 接入新 Agent) -------------------------------------

/** One credential row of the signed-in person, as `GET /v1/account/hands` lists it. */
export interface AccessCredential {
  readonly label: string; readonly engine: string; readonly kind: string;
  readonly issued_at: string | null; readonly expires_at: string | null;
  readonly last_seen: string | null; readonly revoked: boolean;
  readonly oauth_client_id?: string | null; readonly machine_ref?: string | null;
}

/**
 * One line of "what may act as you": an OAuth Agent (one per client, ended by
 * disconnecting it), a desktop device session, or an older program key. The
 * workload kinds a person never handled (bootstrap, client, architecture) and
 * an OC Autopilot machine's key (自动化 › 执行 owns it) are not listed.
 */
export interface AllowedAccess {
  readonly id: string;
  readonly kind: "agent" | "device" | "key";
  readonly name: string;
  readonly since: string | null;
  readonly lastUsed: string | null;
  /** The OAuth client (agent rows) or the credential label (device/key rows). */
  readonly ref: string;
}

export async function accessCredentials(reader: OcReader): Promise<readonly AccessCredential[]> {
  try {
    const out = await reader.account("/v1/account/hands", "GET");
    return (Array.isArray(out.hands) ? out.hands : []) as AccessCredential[];
  } catch (error) {
    if ((error as { status?: unknown }).status === 0) throw error;
    throw rejected(502, "access_unavailable");
  }
}

function later(a: string | null, b: string | null | undefined): string | null {
  if (!b) return a;
  return !a || b > a ? b : a;
}

export function allowedAccess(rows: readonly AccessCredential[], agentNames: ReadonlyMap<string, string>, now = Date.now()): readonly AllowedAccess[] {
  const live = rows.filter((row) => !row.revoked && (!row.expires_at || Date.parse(row.expires_at) > now));
  const agents = new Map<string, { since: string | null; lastUsed: string | null }>();
  const lines: AllowedAccess[] = [];
  for (const row of live) {
    if (row.kind === "oauth_mcp" && row.oauth_client_id) {
      const entry = agents.get(row.oauth_client_id) ?? { since: row.issued_at, lastUsed: null };
      entry.since = entry.since && row.issued_at && row.issued_at > entry.since ? entry.since : row.issued_at ?? entry.since;
      entry.lastUsed = later(entry.lastUsed, row.last_seen);
      agents.set(row.oauth_client_id, entry);
    } else if (row.kind === "app_session") {
      lines.push({ id: `device:${row.label}`, kind: "device", name: row.label, since: row.issued_at, lastUsed: row.last_seen, ref: row.label });
    } else if (row.kind === "hand" && !row.label.endsWith("-autopilot")) {
      lines.push({ id: `key:${row.label}`, kind: "key", name: row.label, since: row.issued_at, lastUsed: row.last_seen, ref: row.label });
    }
  }
  const agentLines = [...agents].map(([client, entry]) => ({
    id: `agent:${client}`, kind: "agent" as const, name: agentNames.get(client) ?? "MCP Agent",
    since: entry.since, lastUsed: entry.lastUsed, ref: client,
  }));
  return [...agentLines, ...lines];
}

const CREDENTIAL_LABEL = /^[A-Za-z0-9][A-Za-z0-9._-]{0,47}$/;

/** End one device session or older program key at once (`DELETE /v1/account/credentials/{kind}/{label}`). */
export async function revokeCredential(reader: OcReader, kind: "app_session" | "hand", label: string): Promise<{ ok: true }> {
  if (!CREDENTIAL_LABEL.test(label)) throw rejected(404, "not_found");
  const out = await reader.account(`/v1/account/credentials/${kind}/${label}`, "DELETE");
  if (out?.ok !== true) throw rejected(404, "not_found");
  return { ok: true };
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
