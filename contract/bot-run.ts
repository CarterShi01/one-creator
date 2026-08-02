import type { Ref } from "./cockpit.js";
import type { BotContext } from "./consult.js";
import type { LlmUsage, SemanticRef } from "./semantic.js";
import type { AuditStatus } from "./receipt.js";
import type {
  BotToolAuthorization,
  BotToolCall,
  BotToolResult,
} from "./bot-tool.js";

export type BotRunIntent = "ask" | "change" | "delegate" | "manage-infra";

/**
 * 这次提问**从哪个面发起** —— 决定它能拿到多大的工具集(action-plane §6)。
 *
 * · `rail` —— 常驻浮窗。一次性、无状态、窄栏。**零写权限**:所有写(含记录杂思)都在行动面。
 *             这不是保守,是边界清晰:浮窗随时随地都在,给它写权就等于把写权铺满全屏幕。
 * · `act`  —— 行动面。多轮、有状态、有 canvas 放草稿,可以编排写工具。
 *
 * 缺省是 `rail`(fail-safe):没声明来源的调用方只配拿到最窄的那一档。
 * 收窄是**构造式**的(见 `manifest.ts`:rail 直接把 `effect:"write"` 整类剔掉),
 * 不是靠模型自觉,也不是靠前端不显示按钮。
 */
export type BotRunSurface = "rail" | "act";

export type BotRunState =
  | "running"
  | "awaiting_observation"
  | "awaiting_decision"
  | "succeeded"
  | "failed"
  | "canceled";

export interface BotRunStep {
  sequence: number;
  at: string;
  kind: "model" | "tool-call" | "tool-result" | "effect" | "decision";
  summary: string;
}

export interface BotPendingAction {
  kind: "effect" | "decision";
  title: string;
  description: string;
  authorization: BotToolAuthorization;
  call: BotToolCall;
}

export interface BotAnswer {
  text: string;
  jumps: Ref[];
  sources_used: string[];
  semantic_refs: SemanticRef[];
  tool_refs: string[];
  catalog_revision: string;
  llm_usage: LlmUsage;
  audit?: AuditStatus;
}

export interface BotRunView {
  id: string;
  state: BotRunState;
  question: string;
  context?: BotContext;
  intent: BotRunIntent;
  steps: BotRunStep[];
  pending?: BotPendingAction;
  answer?: BotAnswer;
  last_result?: Omit<BotToolResult, "content">;
  receipt?: unknown;
  error?: string;
  created_at: string;
  updated_at: string;
  expires_at: string;
}

export interface BotRunCreateRequest {
  question: string;
  context?: BotContext;
  intent?: BotRunIntent;
  /** 缺省 `rail` —— 未声明来源者只配拿最窄的工具集(见 `BotRunSurface`)。 */
  surface?: BotRunSurface;
  /**
   * 这一轮属于哪个 L1 行动(`ActionFlowDescriptor.id`)。
   *
   * ★ 给了就**按该行动的 `tools` 再收窄一次** manifest(action-plane §7.1:
   * 「manifest 按 Action 收窄,不给全量工具」)——「记录杂思」不需要任何读工具,
   * 没有理由让它看得见 `board.*`。收窄是**构造式**的:不在闭集里的工具连编译都进不去,
   * 不指望模型自觉。
   *
   * 不认识的 id 一律拒绝(不是忽略)——「悄悄降级成全量工具」正是这道闸要防的事。
   */
  flow_id?: string;
}

export interface BotRunObservationRequest {
  call_id: string;
  state: "succeeded" | "failed";
  observation: string;
}

export interface BotRunDecisionRequest {
  call_id: string;
  decision: "approve" | "reject";
}
