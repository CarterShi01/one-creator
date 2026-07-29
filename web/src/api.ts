import type { CockpitSnapshot } from "./types";
import type { AskMode } from "../../contract/consult";
import type { ChangeDraftResult, InteractionResult, RunDraftResult } from "../../contract/interaction";
import type { AuditStatus, ChangeReceipt, RunReceipt } from "../../contract/receipt";
import type {
  CreationStepRequest,
  CreationStepResult,
  ProjectCreateRequest,
  ProjectCreateResponse,
} from "../../contract/creation";
import type { WorkItemCreateRequest, WorkItemCreateResponse } from "../../contract/work-item";
import type { DynamicContextRef } from "../../contract/context";
import type { LlmUsage, SemanticRef } from "../../contract/semantic";
import type { UiActionProposal } from "../../contract/ui-action";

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

export function fetchCockpit(refresh = false): Promise<CockpitSnapshot> {
  return call<CockpitSnapshot>(`/api/cockpit${refresh ? "?refresh=1" : ""}`);
}

export interface AskResult {
  answer: string;
  jumps: { label: string; href: string }[];
  sources_used: string[];
  semantic_refs?: SemanticRef[];
  catalog_revision?: string;
  semantic_fallback?: boolean;
  dynamic_context?: DynamicContextRef[];
  context_fallback?: boolean;
  llm_usage?: LlmUsage;
  suggested_actions?: UiActionProposal[];
  /** 走了咨询路时带上 —— 前端据此显示"这条是 <profile> 回答的"。 */
  consulted?: { profile: string; task: string; elapsed_ms?: number; truncated?: boolean };
  /** 分诊器输出不可信 / 过不了闸时降级为直答的标记。 */
  triage_fallback?: boolean;
  audit?: AuditStatus;
}

/**
 * 问系统。`context` = **我此刻在看什么**(常驻对话栏),服务端按闭集校验、不合法就整个丢掉。
 *
 * 它不只是省打字:两阶段分诊器本来要从自然语言猜 scope,有了当前频道它不用猜 ——
 * 分诊准确率直接提升,且少一次"编一个不存在的 slug"的机会。
 */
export function ask(
  q: string,
  context?: { view: string; selection?: string },
  mode: AskMode = "auto",
): Promise<AskResult> {
  return call<AskResult>("/api/ask", {
    method: "POST",
    body: JSON.stringify(context ? { q, context, mode } : { q, mode }),
  });
}

export function compileChange(
  utterance: string,
  context?: { view: string; selection?: string },
): Promise<InteractionResult> {
  return call<InteractionResult>("/api/interaction/compile", {
    method: "POST",
    body: JSON.stringify(context ? { utterance, context } : { utterance }),
  });
}

export function confirmChange(draft: ChangeDraftResult): Promise<ChangeReceipt> {
  if (!draft.confirmation_token) {
    return Promise.reject(new ApiError(409, "draft_unsigned", "草案没有确认签名,请重新生成"));
  }
  return call<ChangeReceipt>("/api/interaction/confirm", {
    method: "POST",
    body: JSON.stringify({
      command: draft.command,
      proposal: draft.proposal,
      confirmation_token: draft.confirmation_token,
    }),
  });
}

export function compileRun(
  utterance: string,
  context?: { view: string; selection?: string },
): Promise<InteractionResult> {
  return call<InteractionResult>("/api/run/compile", {
    method: "POST",
    body: JSON.stringify(context ? { utterance, context } : { utterance }),
  });
}

export function confirmRun(draft: RunDraftResult): Promise<RunReceipt> {
  if (!draft.confirmation_token) {
    return Promise.reject(new ApiError(409, "draft_unsigned", "任务草案没有确认签名,请重新生成"));
  }
  return call<RunReceipt>("/api/run/confirm", {
    method: "POST",
    body: JSON.stringify({
      command: draft.command,
      plan: draft.plan,
      confirmation_token: draft.confirmation_token,
    }),
  });
}

export function createWorkItem(draft: WorkItemCreateRequest): Promise<WorkItemCreateResponse> {
  return call<WorkItemCreateResponse>("/api/work-items", {
    method: "POST",
    body: JSON.stringify(draft),
  });
}

export function stepCreation(request: CreationStepRequest): Promise<CreationStepResult> {
  return call<CreationStepResult>("/api/creation/step", {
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
  /** project/team 可选:分工维度,值域由 team/core/labels.yaml 定。 */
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
 * `"submitted"` 保留在类型里只为兼容历史快照里的旧意图记录,新链路不会产生它。
 */
export function submitIntent(
  draft: IntentDraft,
): Promise<{ id: string; state: "applied" | "submitted"; result?: unknown; audit?: AuditStatus }> {
  return call("/api/intent", { method: "POST", body: JSON.stringify(draft) });
}
