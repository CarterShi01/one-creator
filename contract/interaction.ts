import type { Ref } from "./cockpit.js";
import type { IntentTarget } from "./intent.js";

/** 人的动作语义。它描述意图,不描述底层执行状态。 */
export const COMMAND_KINDS = ["ask", "declare", "delegate", "control", "remember"] as const;
export type CommandKind = (typeof COMMAND_KINDS)[number];

/** 编译后的去向。真正权限仍由目标路径自己的 validator / private surface 裁决。 */
export const COMMAND_ROUTES = ["direct", "intent", "consult", "run", "external"] as const;
export type CommandRoute = (typeof COMMAND_ROUTES)[number];

export interface ContextRef {
  kind: "view" | "area" | "goal" | "project" | "team" | "role" | "team-resource" | "infra" | "message";
  id: string;
  label?: string;
  ref?: Ref;
}

/**
 * 人分辨率的交互编译产物。无状态、不落盘,不是 board/card/run 的替代物。
 * 持久执行一旦发生,权威标识只能来自 one-creator 的真相源。
 */
export interface CommandEnvelope {
  id: string;
  utterance: string;
  kind: CommandKind;
  context: ContextRef[];
  desired_outcome?: string;
  success?: string[];
  constraints?: string[];
  route: CommandRoute;
  requires_confirmation: boolean;
}

/** 可经现有 `/api/intent` 提交的五类声明草案。 */
export interface IntentProposal {
  target: IntentTarget;
  op?: "upsert";
  content: string;
  scope?: "project" | "resource" | "role";
  slug?: string;
  title?: string;
  category?: string;
  division?: string;
  area?: string;
  horizon?: string;
  success?: string[];
  standard?: string;
  objects?: string[];
  goals?: string[];
}

export interface ChangeField {
  field: string;
  before: { state: "known" | "unset" | "missing" | "unknown"; value?: unknown };
  after: unknown;
}

export interface ChangePreview {
  target: IntentTarget;
  slug: string;
  mode: "create" | "update" | "unknown";
  fields: ChangeField[];
  warning?: string;
}

export interface AnswerResult {
  type: "answer";
  source: "snapshot" | "profile";
  answer: string;
  refs: Ref[];
  consulted?: { profile: string; task: string; elapsed_ms?: number; truncated?: boolean };
  fallback?: boolean;
}

export interface ChangeDraftResult {
  type: "change_draft";
  command: CommandEnvelope;
  proposal: IntentProposal;
  preview: ChangePreview;
  /** Panel 在 HTTP 边界补的进程级 HMAC;纯编译器测试中可缺。 */
  confirmation_token?: string;
}

/** P4 前只作为闭集占位;P3 不创建或持久化 run。 */
export interface RunDraftResult {
  type: "run_draft";
  command: CommandEnvelope;
  plan: RunPlanProposal;
  /** Panel 在 HTTP 边界补的进程级 HMAC;纯编译器测试中可缺。 */
  confirmation_token?: string;
}

/** 直接派发只接受一个可独立验收的 Hermes 卡。复杂 DAG 一律路由 `/work plan`。 */
export interface RunPlanProposal {
  mode: "single-card";
  project: string;
  title: string;
  assignee: string;
  body: string;
  success: string[];
  constraints: string[];
}

export interface RouteResult {
  type: "route";
  command: CommandEnvelope;
  destination: Ref;
  guide: string;
}

export interface ClarifyResult {
  type: "clarify";
  question: string;
  missing: string[];
}

export interface RejectedResult {
  type: "rejected";
  reason: string;
  fields?: string[];
}

export type InteractionResult =
  | AnswerResult
  | ChangeDraftResult
  | RunDraftResult
  | RouteResult
  | ClarifyResult
  | RejectedResult;
