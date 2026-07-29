import type { UiActionProposal, UiActionResult } from "./ui-action.js";

export type BotRunState = "awaiting_consent" | "running" | "succeeded" | "failed" | "canceled";

export interface BotRunStep {
  at: string;
  kind: "consent" | "effect" | "observation" | "cancel";
  summary: string;
}

export interface BotRun {
  id: string;
  state: BotRunState;
  proposal: UiActionProposal;
  steps: BotRunStep[];
  result?: UiActionResult;
}

export type BotRunEvent =
  | { type: "consent"; at: string }
  | { type: "effect-succeeded"; at: string; result: Extract<UiActionResult, { state: "succeeded" }> }
  | { type: "effect-failed"; at: string; result: Extract<UiActionResult, { state: "failed" }> }
  | { type: "cancel"; at: string };
