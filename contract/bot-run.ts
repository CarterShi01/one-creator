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
