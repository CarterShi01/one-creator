import type {
  AutomationPage,
  CockpitOverview,
  CreateOptions,
  DeskPage,
  KnowledgePage,
  SpacePage,
  ResourcePage,
  SystemPage,
} from "../../contract/experience";
import type { AuditStatus } from "../../contract/receipt";
import type {
  ProjectCreateRequest,
  ProjectCreateResponse,
} from "../../contract/creation";
import type {
  CronActionRequest,
  CronJobDetail,
  CronRunDetail,
  CronRunPage,
} from "../../contract/cron";
import { ACTION_FLOW_CATALOG, type ActionFlowDescriptor } from "../../contract/action-flow";
import type { NoteCaptureRequest, NoteCaptureResult } from "../../contract/notebook";
import type { ProjectTaskPage, TaskMutationRequest } from "../../contract/task";
import type { McpRoleMap } from "../../contract/role-map";
import type {
  ProjectWorkspaceMutation, RuntimeCenterPage, RuntimeRunnerMutation,
} from "../../contract/runtime-center";
import type { SessionCandidatePage, TaskExecutionView } from "../../contract/task-execution";
import type {
  AssistantApprovalChoice,
  AssistantEvent,
  AssistantMessageMode,
  AssistantRun,
} from "../../contract/assistant";

/**
 * `/api` 客户端 —— 前端与公网面板服务之间的唯一通道。
 *
 * 法则 2(只投影不持真相):这里仅暴露显式契约端点。
 * 前端不持真相;写动作走私域权威工具,Records 重试还必须带 panel 签过的精确 metadata。
 */

const BASE = import.meta.env.VITE_OC_API_BASE ?? "";

/**
 * 离线开发(PLAN M2:"前端可完全离线开发")。它归在这里而不是某个组件里:
 * "要不要碰后端"是本模块的职责,散在多处就会出现"离线了但还在请求"这种半离线态。
 */
export const OFFLINE = import.meta.env.VITE_OC_OFFLINE === "1";
/** 人工调试的真实线上模式。只控制可见警示,不参与取数或权限。 */
export const LIVE_DEBUG = import.meta.env.VITE_OC_LIVE === "1";

/**
 * 会话掉了的广播。会话是服务端发的 HttpOnly cookie,前端**看不到它何时过期** ——
 * 只能等一个 401 回来才知道。所以不推"剩余时长"这类会跟真相漂移的推断,
 * 就拿 401 当事实,撑起登录页。
 */
export const UNAUTHORIZED_EVENT = "oc:unauthorized";

export class ApiError extends Error {
  // 显式字段而非构造器参数属性:tsconfig 开了 erasableSyntaxOnly(类型必须可纯擦除)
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
      // 会话是 HttpOnly cookie:不带凭据等于没登录。显式写出来,别靠默认值吃饭。
      credentials: "same-origin",
      headers: { "content-type": "application/json", ...init?.headers },
    });
  } catch (e) {
    // 断网/服务没起来:给一个能读懂的因由,别让上层只看到 "Failed to fetch"
    throw new ApiError(0, "连不上面板服务", e instanceof Error ? e.message : String(e));
  }

  const body = await res.json().catch(() => ({}));
  if (!res.ok) {
    // 只有"受保护的调用被拒"才算会话掉了。
    // · `/api/login` 的 401 = 密码不对,广播它只会让登录页把自己重置掉;
    // · `/api/me` 是探针(免准入),它回 401 只能是这个端口后面压根不是面板服务 ——
    //   拿它当"会话过期"会把人扔回一个登了也没用的登录页。
    if (res.status === 401 && path !== "/api/login" && path !== "/api/me") {
      window.dispatchEvent(new Event(UNAUTHORIZED_EVENT));
    }
    const b = body as { error?: string; detail?: string };
    throw new ApiError(res.status, b.error ?? `HTTP ${res.status}`, b.detail ?? body);
  }
  return body as T;
}

/** 准入现状。`login_required=false` = 这台根本没开登录(本机开发、只用 token 守门、或 bypass 开着)。 */
export interface Me {
  login_required: boolean;
  authed: boolean;
  user: string | null;
  /** `OC_LOGIN_BYPASS=1`。真则顶栏挂角标 —— 免登录必须在屏幕上看得见。 */
  bypass?: boolean;
  principal: PrincipalInfo | null;
}

export type PrincipalInfo =
  | { kind: "founder"; id: string; permissions: string[]; permission_revision: number }
  | { kind: "partner"; id: string; permissions: string[]; permission_revision: number };

export function fetchMe(): Promise<Me> {
  return call<Me>("/api/me");
}

export interface PermissionDefinition {
  id: string;
  label: string;
  description: string;
  risk: "standard" | "elevated";
  default_profiles: string[];
}

export interface PermissionCatalog {
  version: number;
  profiles: Array<{ id: string; label: string; description: string }>;
  permissions: PermissionDefinition[];
  fixed_permissions: Array<{
    id: string; label: string; description: string; delegable: boolean;
  }>;
}

export interface AccountMember {
  id: string;
  display_name: string;
  role: "owner" | "member";
  status: "invited" | "active" | "suspended";
  last_login_at: string | null;
  permission_profile: string;
  permission_overrides: Record<string, boolean>;
  permission_revision: number;
  effective_permissions: string[];
}

export interface MembersPage {
  ok: true;
  users: AccountMember[];
  catalog: PermissionCatalog;
}

export function fetchMembers(): Promise<MembersPage> {
  return call("/api/members");
}

export function fetchMyPermissions(): Promise<{
  ok: true;
  effective_permissions: string[];
  permission_revision: number;
  catalog: PermissionCatalog;
}> {
  return call("/api/my-permissions");
}

export function inviteMember(input: {
  user_id: string; display_name: string; ttl_days?: number;
}): Promise<{ ok: true; code: string; user: AccountMember }> {
  return call("/api/members/invite", { method: "POST", body: JSON.stringify(input) });
}

export function updateMemberStatus(userId: string, status: "active" | "suspended") {
  return call<{ ok: true; user: AccountMember }>("/api/members/status", {
    method: "POST", body: JSON.stringify({ user_id: userId, status }),
  });
}

export function revokeMemberSessions(userId: string) {
  return call<{ ok: true; user: AccountMember }>("/api/members/revoke-sessions", {
    method: "POST", body: JSON.stringify({ user_id: userId }),
  });
}

export interface MemberCredential {
  label: string;
  engine: string;
  kind: "hand" | "architecture" | "client" | "bootstrap";
  issued_at: string | null;
  expires_at: string | null;
  last_seen: string | null;
  revoked: boolean;
}

export function fetchMemberCredentials(userId: string) {
  return call<{ ok: true; credentials: MemberCredential[] }>(
    `/api/members/credentials?user_id=${encodeURIComponent(userId)}`,
  );
}

export function revokeMemberCredential(userId: string, credential: Pick<MemberCredential, "label" | "kind">) {
  return call<{ ok: true }>("/api/members/credentials/revoke", {
    method: "POST",
    body: JSON.stringify({ user_id: userId, label: credential.label, kind: credential.kind }),
  });
}

export function updateMemberPermissions(input: {
  user_id: string;
  permission_profile: string;
  permission_overrides: Record<string, boolean>;
  expected_revision: number;
}) {
  return call<{ ok: true; changed: boolean; user: AccountMember }>("/api/members/permissions", {
    method: "POST", body: JSON.stringify(input),
  });
}

// ── Resident Hermes assistant ────────────────────────────────────────────

export function fetchAssistantCapabilities(): Promise<Record<string, unknown>> {
  return call("/api/assistant/capabilities");
}

export function fetchAssistantComponents(): Promise<Record<string, unknown>> {
  return call("/api/assistant/components");
}

export function fetchAssistantSessions(): Promise<Record<string, unknown>> {
  return call("/api/assistant/sessions");
}

export function fetchAssistantSession(sessionId: string): Promise<Record<string, unknown>> {
  return call(`/api/assistant/sessions/${encodeURIComponent(sessionId)}`);
}

export function startAssistantTurn(request: {
  message: string;
  session_id?: string;
  action_target_ref?: string;
}): Promise<AssistantRun> {
  return call("/api/assistant/turns", {
    method: "POST",
    body: JSON.stringify(request),
  });
}

export function fetchAssistantRun(runId: string): Promise<AssistantRun> {
  return call(`/api/assistant/runs/${encodeURIComponent(runId)}`);
}

export function stopAssistantRun(runId: string): Promise<Record<string, unknown>> {
  return call(`/api/assistant/runs/${encodeURIComponent(runId)}/stop`, {
    method: "POST", body: "{}",
  });
}

export function approveAssistantRun(
  runId: string, approvalId: string, choice: AssistantApprovalChoice,
): Promise<Record<string, unknown>> {
  return call(`/api/assistant/runs/${encodeURIComponent(runId)}/approval`, {
    method: "POST", body: JSON.stringify({ approval_id: approvalId, choice }),
  });
}

export function clarifyAssistantRun(
  runId: string, clarificationId: string, response: string,
): Promise<Record<string, unknown>> {
  return call(`/api/assistant/runs/${encodeURIComponent(runId)}/clarification`, {
    method: "POST", body: JSON.stringify({ clarification_id: clarificationId, response }),
  });
}

export function messageAssistantRun(
  runId: string, message: string, mode: AssistantMessageMode,
): Promise<Record<string, unknown>> {
  return call(`/api/assistant/runs/${encodeURIComponent(runId)}/messages`, {
    method: "POST", body: JSON.stringify({ message, mode }),
  });
}

/** Read the Panel-relayed SSE without introducing a second event store. */
export async function streamAssistantEvents(
  runId: string,
  options: {
    cursor?: string | null;
    signal: AbortSignal;
    onEvent: (event: AssistantEvent) => void;
  },
): Promise<void> {
  const query = options.cursor ? `?cursor=${encodeURIComponent(options.cursor)}` : "";
  let response: Response;
  try {
    response = await fetch(`${BASE}/api/assistant/runs/${encodeURIComponent(runId)}/events${query}`, {
      credentials: "same-origin",
      headers: { accept: "text/event-stream" },
      signal: options.signal,
    });
  } catch (error) {
    if (options.signal.aborted) return;
    throw new ApiError(0, "连不上助理事件流", error);
  }
  if (!response.ok) {
    if (response.status === 401) window.dispatchEvent(new Event(UNAUTHORIZED_EVENT));
    const value = await response.json().catch(() => ({})) as { error?: string; detail?: string };
    throw new ApiError(response.status, value.error ?? `HTTP ${response.status}`, value.detail);
  }
  if (!response.body) throw new ApiError(502, "助理事件流没有响应体");
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let pending = "";
  while (true) {
    const { done, value } = await reader.read();
    pending += decoder.decode(value, { stream: !done }).replace(/\r\n/g, "\n");
    let boundary = pending.indexOf("\n\n");
    while (boundary >= 0) {
      const frame = pending.slice(0, boundary);
      pending = pending.slice(boundary + 2);
      const data = frame.split("\n")
        .filter((line) => line.startsWith("data:"))
        .map((line) => line.slice(5).trimStart())
        .join("\n");
      if (data) {
        try {
          const event = JSON.parse(data) as AssistantEvent;
          options.onEvent(event);
        } catch {
          options.onEvent({ event: "message.raw", payload: { invalid_json: true } });
        }
      }
      boundary = pending.indexOf("\n\n");
    }
    if (done) break;
  }
}

export function login(user: string, password: string): Promise<{ ok: true; user: string | null; principal: PrincipalInfo }> {
  return call("/api/login", { method: "POST", body: JSON.stringify({ user, password }) });
}

export function logout(): Promise<{ ok: true }> {
  return call("/api/logout", { method: "POST" });
}

/**
 * 用邀请码激活并自设密码(实施计划 W0)。
 *
 * 与 `login` 并列而不是它的一个分支:激活的人**还没有身份**,
 * 而登录的人是在证明一个已有身份。两件事失败模式也不同
 * (前者是"码不对/过期/用过",后者是"用户名或密码不对")。
 */
export function activate(
  code: string,
  password: string,
): Promise<{ ok: true; user: string; principal: PrincipalInfo }> {
  return call("/api/activate", { method: "POST", body: JSON.stringify({ code, password }) });
}

/** 一台已接入的机器(实施计划 W4)。**永不含 token 材料。** */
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
 * 签发一台新机器。
 *
 * ★ 返回的 `install_command` 里内嵌**只显示一次**的 token —— 私域也复现不出来。
 * 前端必须让人当场复制;关掉就只能重新签发一把(旧的会被自动作废)。
 */
export function issueHand(
  label: string,
  engine: string,
): Promise<{ ok: true; label: string; engine: string; install_command: string; token_shown_once: true }> {
  return call("/api/hands", { method: "POST", body: JSON.stringify({ label, engine }) });
}

/**
 * 记下「这个目录不会变成项目」。
 *
 * 只撤下一条建议,不创建也不删除任何东西 —— 反向的那一步(接入)要建 Project,
 * 走 project 自己要人确认的写口,不在这条路上。
 */
export function revokeHand(label: string): Promise<{ ok: true; note: string }> {
  return call(`/api/hands/${encodeURIComponent(label)}`, { method: "DELETE" });
}

export function fetchOverview(): Promise<CockpitOverview> {
  return call("/api/overview");
}

export function fetchSpacePage(): Promise<SpacePage> {
  return call("/api/space");
}

export function fetchResourcePage(kind: string, id: string): Promise<ResourcePage> {
  return call(`/api/space/${encodeURIComponent(kind)}/${encodeURIComponent(id)}`);
}

export function fetchProjectTasks(project: string): Promise<ProjectTaskPage> {
  return call<ProjectTaskPage>(`/api/projects/${encodeURIComponent(project)}/tasks`);
}

export function mutateProjectTask(project: string, request: TaskMutationRequest): Promise<unknown> {
  return call(`/api/projects/${encodeURIComponent(project)}/tasks`, {
    method: "POST", body: JSON.stringify(request),
  });
}

export function fetchRuntimeCenter(): Promise<RuntimeCenterPage> {
  return call<RuntimeCenterPage>("/api/runtime-center");
}

export function mutateRuntimeRunner(request: RuntimeRunnerMutation): Promise<unknown> {
  const path = request.action === "create" ? "/api/runtime/runners"
    : `/api/runtime/runners/${encodeURIComponent(request.runner_ref)}`;
  return call(path, {
    method: request.action === "create" ? "POST" : "PATCH",
    body: JSON.stringify(request),
  });
}

export function setProjectAutomation(project: string, request: {
  enabled: boolean; max_concurrency?: number; expected_revision?: number;
}): Promise<unknown> {
  return call(`/api/projects/${encodeURIComponent(project)}/automation`, {
    method: "PUT", body: JSON.stringify(request),
  });
}

export function mutateProjectWorkspace(request: ProjectWorkspaceMutation): Promise<unknown> {
  return call(`/api/projects/${encodeURIComponent(request.project)}/workspace`, {
    method: "PUT", body: JSON.stringify(request),
  });
}

export function fetchTaskExecution(project: string, taskId: string): Promise<TaskExecutionView> {
  return call(`/api/projects/${encodeURIComponent(project)}/tasks/${encodeURIComponent(taskId)}/execution`);
}

export function fetchSessionCandidates(project: string, taskId: string): Promise<SessionCandidatePage> {
  return call(`/api/projects/${encodeURIComponent(project)}/tasks/${encodeURIComponent(taskId)}/session-candidates`);
}

export function createManualTaskSession(project: string, taskId: string, request: {
  request_id: string; provider_agent_ref: string; dispatch_initial: boolean;
  initial_message?: string;
}): Promise<unknown> {
  return call(`/api/projects/${encodeURIComponent(project)}/tasks/${encodeURIComponent(taskId)}/sessions`, {
    method: "POST", body: JSON.stringify(request),
  });
}

export function attachTaskSession(project: string, taskId: string, request: {
  request_id: string; provider_session_ref: string;
}): Promise<unknown> {
  return call(`/api/projects/${encodeURIComponent(project)}/tasks/${encodeURIComponent(taskId)}/sessions/attach`, {
    method: "POST", body: JSON.stringify(request),
  });
}

export function releaseTaskSession(bindingId: string, expectedRevision: number): Promise<unknown> {
  return call(`/api/task-session-bindings/${encodeURIComponent(bindingId)}`, {
    method: "DELETE", body: JSON.stringify({ expected_revision: expectedRevision }),
  });
}

export function changeAttemptControl(attemptId: string, action: "takeover" | "return",
                                     expectedRevision: number): Promise<unknown> {
  return call(`/api/attempts/${encodeURIComponent(attemptId)}/${action}`, {
    method: "POST", body: JSON.stringify({ expected_revision: expectedRevision }),
  });
}

export function fetchAutomationPage(): Promise<AutomationPage> {
  return call("/api/automation");
}

export function fetchKnowledgePage(): Promise<KnowledgePage> {
  return call("/api/knowledge");
}

export function fetchDeskPage(): Promise<DeskPage> {
  return call("/api/desk");
}

export function fetchSystemPage(): Promise<SystemPage> {
  return call("/api/system/status");
}

export function fetchRoleMap(): Promise<McpRoleMap> {
  return call("/api/system/role-map");
}

export function fetchCreateOptions(): Promise<CreateOptions> {
  return call("/api/create/options");
}

export interface TriageMarkDto {
  state: "done" | "snoozed";
  until?: number;
}

export interface TriageStateDto {
  ok: true;
  revision: number;
  marks: Record<string, TriageMarkDto>;
}

export function fetchTriageState(): Promise<TriageStateDto> {
  return call("/api/triage");
}

export function updateTriageState(request:
  | { operation: "mark"; message_id: string; state: "done" | "snoozed" }
  | { operation: "restore"; message_id: string }
  | { operation: "restore_all" }
  | { operation: "prune"; message_ids: string[] },
): Promise<TriageStateDto> {
  return call("/api/triage", { method: "POST", body: JSON.stringify(request) });
}

// ── 定时任务:按需读 + 写动作 ────────────────────────────────────────────────
// 列表由 `/api/automation` 页面查询提供；这里仅保留按需详情与动作。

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
  /** `"running"` 只在 `cron.run` 时出现 —— 前端据此起轮询。 */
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
 * 行动面(action-plane §4)—— 目录是**私域编译出来的闭集**,前端只渲染,不发明条目。
 * `view` 只影响排序(亲和视图置顶),不影响可见性;可见性由 principal 在 panel 侧过滤。
 */
export function fetchActionFlows(view?: string): Promise<{ flows: ActionFlowDescriptor[] }> {
  // 离线开发直接读契约里的闭集 —— 目录本来就是构建期静态的,不需要网络。
  // 这里刻意**不做 audience 过滤**:离线只有一个虚拟 founder,过滤反而会藏掉待验的行动。
  if (OFFLINE) {
    return Promise.resolve({ flows: [...ACTION_FLOW_CATALOG] });
  }
  const query = view ? `?view=${encodeURIComponent(view)}` : "";
  return call(`/api/actions${query}`);
}

/**
 * 记录杂思 / 上浮结论。
 *
 * ⚠️ **请求里没有文件名/路径字段,这是刻意的** —— 落点一律由私域从时间戳生成
 * (见 `contract/notebook.ts` 的注释:那类 `../../` 穿越是真踩过的)。
 */
/**
 * 读一篇笔记的**原文**(ADR 0090)。
 *
 * 正文**不在知识页列表响应里**；索引来自 `/api/knowledge`，
 * 只有人显式点开某一篇时才经这条端点过一次。
 *
 * 服务端按已认证身份与项目边界校验；前端不给入口只影响体感，
 * 边界在服务端。
 *
 * ⚠️ 返回形状是 `{file, content}` —— 这是 `notebook_tools.read()` 的原生形状
 * (`oc_app/capabilities/notebook/role.py`),**不是 `{text}`**。
 * 超过 `limit` 时 `content` 尾部会带 `…(truncated)`,由权威侧截断,前端不再二次截。
 */
export function readNote(path: string): Promise<{ file?: string; content?: string }> {
  return call(`/api/notebook/read?path=${encodeURIComponent(path)}`);
}

export interface MemoryBody {
  ref: string;
  content: string;
  bytes: number;
  size: number;
  truncated: boolean;
}

export function readMemory(ref: string, byteBudget = 64 * 1024): Promise<MemoryBody> {
  return call(`/api/memory/read?ref=${encodeURIComponent(ref)}&byte_budget=${byteBudget}`);
}

/**
 * One Project Intent node's body, on demand (ADR 0109).
 *
 * The page carries only the graph index — kind, state, title, edges. Prose
 * is fetched a node at a time, exactly as memory and notebook bodies are, so a
 * page refresh never broadcasts every node's full text.
 */
export function readProjectIntentNode(ref: string, byteBudget = 64 * 1024): Promise<MemoryBody> {
  return call(`/api/project-intent/read?ref=${encodeURIComponent(ref)}&byte_budget=${byteBudget}`);
}

export interface DeskEntry {
  ref?: string; path?: string; name?: string; kind?: "file" | "directory";
  size?: number; mtime_ns?: number; mime_type?: string | null; etag?: string | null;
}

export function listDesk(path = "", limit = 200): Promise<{
  ok: boolean; entries?: DeskEntry[]; count?: number; truncated?: boolean;
}> {
  return call(`/api/desk/list?path=${encodeURIComponent(path)}&limit=${limit}`);
}

export function statDesk(path: string): Promise<{ ok: boolean; entry?: DeskEntry }> {
  return call(`/api/desk/stat?path=${encodeURIComponent(path)}`);
}

export function readDesk(path: string, byteBudget = 256 * 1024): Promise<{
  ok: boolean; file?: DeskEntry & { content?: string; encoding?: "utf-8" | "base64"; truncated?: boolean };
}> {
  return call(`/api/desk/read?path=${encodeURIComponent(path)}&byte_budget=${byteBudget}`);
}

function deskMutation(operation: string, body: Record<string, unknown>): Promise<Record<string, unknown>> {
  return call(`/api/desk/${operation}`, { method: "POST", body: JSON.stringify(body) });
}

export const writeDesk = (path: string, content: string, encoding: "utf-8" | "base64" = "utf-8",
  expectedEtag?: string) => deskMutation("write", {
    path, content, encoding, ...(expectedEtag ? { expected_etag: expectedEtag } : {}),
  });
export const mkdirDesk = (path: string) => deskMutation("mkdir", { path });
export const moveDesk = (source: string, target: string, expectedEtag: string) =>
  deskMutation("move", { source, target, expected_etag: expectedEtag });
export const trashDesk = (path: string, expectedEtag: string) =>
  deskMutation("trash", { path, expected_etag: expectedEtag });
export const restoreDesk = (trashId: string) => deskMutation("restore", { trash_id: trashId });

export function captureNote(request: NoteCaptureRequest): Promise<
  NoteCaptureResult & { audit?: AuditStatus }
> {
  return call("/api/notebook/capture", {
    method: "POST",
    body: JSON.stringify(request),
  });
}

/**
 * 意图草案 —— 形状**由私域 `dumper/intents.py` 决定**,不是前端说了算。
 * 契约镜像见 `contract/intent.ts`;改字段先回私域对齐。
 */
export interface IntentDraft {
  target: "team" | "memory" | "project";
  /** 提案正文(≤20000)。memory 经 memory_write 落盘;project 落 description;team 改声明。 */
  content: string;
  /** memory/project 必填的项目 slug;team 填资源名或角色名。 */
  slug?: string;
  title?: string;
  /** project 专用:类目(os|venture|knowledge|growth|ops|lab)。 */
  category?: string;
  /** project/team 可选:分工维度,值域由 oc_app/capabilities/team/profiles 定。 */
  division?: string;
  /** project 专用:唯一归属领域。 */
  area?: string;
  /** project 专用:服务的 active Goal;空数组表示维护型项目。 */
  goals?: string[];
  /** team 必填:resource | role —— 决定改哪份声明。 */
  scope?: "resource" | "role";
  /** memory candidate provenance; panel only accepts a stable records:// receipt ref. */
  source_ref?: string;
}

/**
 * ★ ADR 0072 终态:**写是同步的**。穿隧道直接调私域工具,返回时已经落盘。
 * - 成功 → `state: "applied"`,`result` 是私域工具的原样返回(含写到哪个文件)
 * - 私域闸拒绝 → HTTP 422,`detail` 是**私域给出的真实理由**(如 category 不在值域)
 * - 私域不可达 → HTTP 503,不再假装"已受理"落进一个没人回放的队列
 *
 * `"submitted"` 保留在类型里只为读取已有的旧意图记录，新链路不会产生它。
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

export function submitTeamTaskset(request: {
  skill: string; tasks: Array<Record<string, unknown>>; reviewed: boolean; note?: string;
}): Promise<unknown> {
  return call("/api/team/ops/tasksets", {
    method: "POST", body: JSON.stringify(request),
  });
}

export function runTeamSkillEvolution(request: {
  skill: string; taskset_id: string; backend?: string; model?: string;
  max_tasks?: number; edit_budget?: number; dry_run?: boolean;
}): Promise<unknown> {
  return call("/api/team/ops/runs", {
    method: "POST", body: JSON.stringify(request),
  });
}

export function promoteTeamRun(runId: string, reason = ""): Promise<unknown> {
  return call(`/api/team/ops/runs/${encodeURIComponent(runId)}/promote`, {
    method: "POST", body: JSON.stringify({ reason }),
  });
}

export function createTeamRoutine(request: {
  name: string; skill: string; taskset_id: string; hour: number; minute: number;
  backend?: string; model?: string; max_tasks?: number; edit_budget?: number;
}): Promise<unknown> {
  return call("/api/team/ops/routines", {
    method: "POST", body: JSON.stringify(request),
  });
}

export function changeTeamRoutine(
  routineId: string, action: "disable" | "restore" | "run", dryRun = false,
): Promise<unknown> {
  return call(`/api/team/ops/routines/${encodeURIComponent(routineId)}/${action}`, {
    method: "POST", body: JSON.stringify(action === "run" ? { dry_run: dryRun } : {}),
  });
}
