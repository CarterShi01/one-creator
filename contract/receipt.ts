import type { Ref } from "./cockpit.js";
import type { CommandEnvelope, IntentProposal } from "./interaction.js";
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

export type ReceiptProjection = ChangeReceipt | RouteReceipt;
