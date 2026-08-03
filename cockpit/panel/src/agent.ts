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
 * Agent 中继的 panel 侧边界(镜像 `panel/src/board.ts` / `cron.ts` 的做法)。
 *
 * 这一层做四件事,其余一概不做:
 *   ① **闭集 + 拒绝未知键** —— 不透传 body,轮不到 brain-mcp 去判断格式;
 *   ② **形状校验** —— run_id 要进 URL 与 MCP 参数,松一格就是注入面;
 *   ③ **纵深收窄** —— `always` 在这里再拒一次(brain-mcp 也拒),两道都在;
 *   ④ **可用性语义保真** —— 中继失败与 run 失败是两回事,分开报。
 *
 * ★ **不做**内容过滤:`payload` 里是 agent 的真实输出(token / 工具结果),
 * 那就是用户要看的东西。在这里裁等于替用户决定他能看多少。
 * 浏览器侧当**不可信数据**渲染(React 默认转义)。
 */

type Accepted<T> = { ok: true; value: T } | { ok: false; reason: string };

function object(raw: unknown): Record<string, unknown> | null {
  return raw != null && typeof raw === "object" && !Array.isArray(raw)
    ? raw as Record<string, unknown>
    : null;
}

// 与私域 `gateway_client._ID` 逐字一致。两个边界同一条规则是本仓既定做法。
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

// ── 出境整形(brain-mcp 已白名单过一次,这里是纵深 + 语义保真)──────────────────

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
    // seq 与 type 缺了就无法去重/排序 —— brain-mcp 已丢过一次,这里再挡一次。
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
    // `status` 缺席 = 上游这次没带,**不是** unknown。两者不许混。
    status: source.status == null ? null : toStatus(source.status),
  };
}

// ── 入境校验 ────────────────────────────────────────────────────────────────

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
 * 起 run 的入境闭集。
 *
 * ⚠️ ADR 0088:**删掉了 `profile` / `model` / `provider` / `toolsets` 四个字段。**
 * 它们此前是浏览器可自由指定的字符串(只查长度 ≤200),与 `contract/consult.ts`
 * 那条铁律直接相悖 ——「白名单是**常量**,不是参数;绝不让人/模型自由指定 profile,
 * 否则可以派给 `cto`(能拆卡派活 = 权限放大)」。
 *
 * 终态:座舱**永远只发一个常量 profile** `oc-cockpit`,由私域 `gateway_client`
 * 那侧决定;要换身份走构建期闭集的下拉,不走这个自由字段。
 * `workspace` 保留 —— 它是"在哪个项目目录里干活",不是身份。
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
  // ★ `always` 落在这里 —— 上游的合法值,但座舱刻意不放行(见 contract/agent.ts)。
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
 * brain-mcp 的错误信封 → 中继错误码。
 *
 * ★ 四种失败必须可区分(设计文档 §6):没配 / key 空 / 网络不通 / run 自己失败。
 * 前端按 code 显示四句不同的话 —— 糊成一句"出错了"会让人往完全错误的方向排查。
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
