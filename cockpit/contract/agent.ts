/**
 * Agent 中继契约 —— 座舱与后台 Hermes agent 之间的事件与控制面。
 *
 * 总原则(`one-creator/docs/design/3-surfaces/surfaces.md` §0):**座舱只做页面导航与讲解;
 * 其余一切「问 OC / 让 OC 干活」经 MCP 路由到后台 Hermes** —— 固定 oc-cockpit
 * profile 只经白名单 Brain MCP 访问业务真相，座舱自身只有 metadata 投影。
 *
 * 链路:浏览器 ←SSE← panel ←MCP← brain-mcp ←HTTP /v1← Gateway:8643
 *
 * ★ **事件词汇原样透传,不发明第二套。** 下面的类型是上游 RFC
 * (`hermes-run-adapter-contract.md`)封套的 TypeScript 镜像,不是重新设计。
 * 上游加事件 → 这里 `unknown: true`,座舱看得见"有我不认识的东西",而不是静默变瞎。
 *
 * ⚠️ 契约字段不许在本仓单方面改。要改先回私域对齐 ——
 * 那边 `brain-mcp/domains/agent/gateway_events.py` 是构造式白名单,不 pick 就不存在。
 */

/** 上游 RFC §Event Families 的闭集。 */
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
  // ★ 实际部署的 Hermes Gateway 发的是**另一套名字**(核心机 2026-08-03 实测,见
  //   `docs/handoff/2026-08-03-agent-relay-deploy/002-core-report.md` §A4)。
  //   私域 `gateway_events.py::KNOWN_TYPES` 当时收了,**这边漏了** —— 后果是一条
  //   完整的静默失明链:brain-mcp 认得它们(不打 `unknown`)→ panel 原样透传
  //   → web 的 switch 没有对应 case → 正文落进 `default` 被**丢掉**,
  //   而专门用来暴露"座舱变瞎"的 `unknownEvents` 因为没打标记恒为 0。
  //   净效果:后台真跑完了,浏览器里答案区是空的。
  //   闭集↔消费方的对齐现由 `selftest_agent_relay.py` §8 常驻守。
  "message.delta", "reasoning.available",
  "run.completed", "run.failed", "run.cancelled", "run.canceled",
  "message.raw",
  // 核心机 2026-08-04 T1 live probe 实测:Gateway 用这个名字表示工具完成。
  "tool.completed",
] as const;

export type AgentEventType = (typeof AGENT_EVENT_TYPES)[number];

/** 上游 RFC §Reconnect Metadata 的闭集。`unknown` = 认不出,**不猜**。 */
export const AGENT_RUN_STATUS = [
  "queued", "running", "awaiting_approval", "awaiting_clarify", "paused",
  "cancelling", "cancelled", "failed", "completed", "expired", "unknown",
  // 部署的 Gateway 起 run 时回 `status: "started"`(同 §A4 实测)。
  "started",
] as const;

export type AgentRunStatus = (typeof AGENT_RUN_STATUS)[number];

/**
 * 一条 run 事件。
 *
 * `seq` per-run 单调，`event_id = run_id:seq` 是稳定审计/去重键；cursor 是 Brain
 * journal 返回的最后已见 seq。**重放至少一次** ——
 * 消费方按 `run_id + seq` 去重(panel 与 web 各去一次)。
 */
export interface AgentEvent {
  event_id: string | null;
  seq: number;
  run_id: string | null;
  session_id: string | null;
  /** 已知 type 走闭集;未知 type 原样带回并置 `unknown`。 */
  type: AgentEventType | string;
  created_at: number | null;
  terminal: boolean;
  payload: Record<string, unknown>;
  /** 上游新增了座舱还不认识的事件 —— 标记而非丢弃。 */
  unknown?: true;
}

/** 重连元数据。断线后先拉它,再从 `last_event_id` 续。 */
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
 * 当前 Hermes WebUI 的已知审批选项，只用于标签与兼容默认值。
 *
 * 它**不是** Cockpit 自己的权限闭集：真正可用值来自本次
 * `approval.requested.payload.choices`，Gateway 持有 pending approval 并最终校验语义。
 */
export const AGENT_APPROVAL_CHOICES = ["once", "session", "always", "deny"] as const;
export type AgentApprovalChoice = string;

/** `steer` = 不打断,下一个工具边界注入;`queue` = 排到本轮之后。 */
export const AGENT_MESSAGE_MODES = ["steer", "queue"] as const;
export type AgentMessageMode = (typeof AGENT_MESSAGE_MODES)[number];

/**
 * 起一次后台 run。
 *
 * ⚠️ ADR 0088 删掉了 `profile` / `model` / `provider` / `toolsets` ——
 * 它们曾是浏览器可自由指定的字符串,而 `consult.ts` 的铁律是
 * 「白名单是**常量**不是参数,绝不让人/模型自由指定 profile」。
 * 座舱永远只发一个常量 profile(`oc-cockpit`),换身份走构建期闭集的下拉。
 */
export interface AgentRunStartRequest {
  message: string;
  session_id?: string;
  /** Optional Context-enabled object selected by the current Cockpit Action. */
  action_target_ref?: string;
}

/** SSE 帧。`kind` 让前端一眼分流,不必猜。 */
export type AgentStreamFrame =
  | { kind: "events"; events: AgentEvent[]; cursor: string | null; status: AgentRunStatus | null }
  | { kind: "run"; run: AgentRun }
  /**
   * 中继自身的失败(**不是** run 失败)。四种必须可区分 —— 糊成一个"出错了"
   * 是这条链路最贵的错:没配 / key 空 / 网络不通 / run 失败,要的是四种不同动作。
   */
  | { kind: "relay-error"; code: string; message: string };

/** 终态判定:任一 `terminal` 事件,或 status 落在终态闭集。 */
export const AGENT_TERMINAL_STATUS: readonly AgentRunStatus[] = [
  "cancelled", "failed", "completed", "expired",
];
