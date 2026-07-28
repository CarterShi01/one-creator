import type { Ref } from "./cockpit.js";
import type { CommandEnvelope, IntentProposal, RunPlanProposal } from "./interaction.js";
import type { IntentTarget } from "./intent.js";

export interface ChangeReceipt {
  type: "change_receipt";
  command: CommandEnvelope;
  intent_id: string;
  target: IntentTarget;
  slug: string;
  state: "applied";
  applied_at: string;
  proposal: IntentProposal;
  result?: unknown;
  evidence: Ref[];
}

export interface RouteReceipt {
  type: "route_receipt";
  command: CommandEnvelope;
  destination: Ref;
  guide: string;
}

export interface RunReceipt {
  type: "run_receipt";
  command: CommandEnvelope;
  state: "staged";
  project: string;
  card_ids: number[];
  plan: RunPlanProposal;
  staged_at: string;
  result?: unknown;
  evidence: Ref[];
}

export type ReceiptProjection = ChangeReceipt | RouteReceipt | RunReceipt;
