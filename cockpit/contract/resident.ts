import type { AuditStatus } from "./receipt.js";

export type ResidentControlMode = "api-managed" | "agent-reported";
export type ResidentProviderState = "declared" | "probing" | "ready" | "degraded" | "unavailable" | "stale";
export type ResidentAutomationState = "enabled" | "paused" | "degraded" | "unavailable";
export type ResidentRunState = "queued" | "running" | "succeeded" | "failed" | "cancelled" | "unknown";
export type ResidentConnectionState = "declared" | "authorization-required" | "connected" | "degraded" | "unavailable" | "disabled" | "stale";

export interface ResidentFreshness {
  readonly state: "fresh" | "stale" | "partial" | "unknown";
  readonly ttl_seconds?: number;
  readonly age_seconds?: number;
}

export interface ResidentProvider {
  readonly ref: string;
  readonly kind: string;
  readonly display_name: string;
  readonly state: ResidentProviderState;
  readonly control_mode: ResidentControlMode;
  readonly offers: readonly string[];
  readonly supported_actions: readonly string[];
  readonly observed_at: string | null;
  readonly freshness: ResidentFreshness;
}

export interface ResidentTrigger {
  readonly type: string;
  readonly expression?: string;
  readonly display?: string;
  readonly timezone?: string;
  readonly event_ref?: string;
}

export interface ResidentAutomationSummary {
  readonly ref: string;
  readonly provider_ref: string;
  readonly name: string;
  readonly state: ResidentAutomationState;
  readonly enabled: boolean;
  readonly trigger: ResidentTrigger;
  readonly instruction_available: boolean;
  readonly next_run_at: string | null;
  readonly last_run_at: string | null;
  readonly last_status: string | null;
  readonly revision: string;
  readonly control_mode: ResidentControlMode;
  readonly supported_actions: readonly string[];
  readonly observed_at: string | null;
  readonly freshness: ResidentFreshness;
}

export interface ResidentAutomation extends ResidentAutomationSummary {
  readonly instruction: string;
  readonly instruction_kind: "agent" | "script";
  readonly context_refs: readonly string[];
  readonly output_policy: Readonly<Record<string, unknown>>;
  readonly runtime_overrides: {
    readonly model?: string;
    readonly provider?: string;
    readonly skills?: readonly string[];
  };
  readonly last_error: string | null;
}

export interface ResidentUsage {
  readonly model?: string;
  readonly provider?: string;
  readonly estimated_cost_usd?: number;
  readonly duration_seconds?: number;
  readonly duration_ms?: number;
  readonly input_tokens?: number;
  readonly output_tokens?: number;
  readonly total_tokens?: number;
  readonly cost_usd?: number;
}

export interface ResidentRun {
  readonly ref: string;
  readonly automation_ref: string;
  readonly provider_ref: string;
  readonly state: ResidentRunState;
  readonly observed_at: string | number | null;
  readonly summary: string;
  readonly size?: number;
  readonly usage: ResidentUsage;
  readonly output_available: boolean;
  readonly outputs: readonly { readonly ref: string; readonly kind: string }[];
  readonly supported_actions: readonly string[];
  readonly freshness: ResidentFreshness;
}

export interface ResidentConnection {
  readonly ref: string;
  readonly provider_ref: string;
  readonly name: string;
  readonly kind: string;
  readonly direction: "inbound" | "outbound" | "internal";
  readonly state: ResidentConnectionState;
  readonly description: string;
  readonly implementation: string;
  readonly evidence: string;
  readonly detail_code: string;
  readonly observed_at: string | null;
  readonly control_mode: ResidentControlMode;
  readonly supported_actions: readonly string[];
  readonly freshness: ResidentFreshness;
}

export interface ResidentAutomationPage {
  readonly schema: "oc.resident-automation-page/1";
  readonly observed_at: string;
  readonly providers: readonly ResidentProvider[];
  readonly automations: readonly ResidentAutomationSummary[];
  readonly partial: boolean;
  readonly sources: readonly Readonly<Record<string, unknown>>[];
}

export interface ResidentRunPage {
  readonly schema: "oc.resident-runs/1";
  readonly automation_ref: string;
  readonly runs: readonly ResidentRun[];
  readonly total: number;
  readonly next_cursor: string | null;
}

export interface ResidentRunOutput {
  readonly run_ref: string;
  readonly content: string;
  readonly truncated: boolean;
  readonly usage: ResidentUsage;
}

export interface ResidentConnectionsPage {
  readonly schema: "oc.resident-connections-page/1";
  readonly observed_at: string;
  readonly providers: readonly ResidentProvider[];
  readonly connections: readonly ResidentConnection[];
  readonly partial: boolean;
  readonly sources: readonly Readonly<Record<string, unknown>>[];
}

export type ResidentAutomationActionRequest =
  | { readonly action: "create"; readonly provider_ref: string; readonly name: string; readonly instruction: string; readonly schedule: string; readonly output_mode: string; readonly model?: string }
  | { readonly action: "update"; readonly automation_ref: string; readonly expected_revision: string; readonly name: string; readonly instruction: string; readonly schedule: string; readonly output_mode: string; readonly model?: string }
  | { readonly action: "pause"; readonly automation_ref: string; readonly expected_revision: string; readonly reason?: string }
  | { readonly action: "resume"; readonly automation_ref: string; readonly expected_revision: string }
  | { readonly action: "delete"; readonly automation_ref: string; readonly expected_revision: string }
  | { readonly action: "start"; readonly automation_ref: string; readonly reason?: string };

export interface ResidentAutomationActionResult {
  readonly ok: true;
  readonly state: string | null;
  readonly automation_ref: string;
  readonly automation?: ResidentAutomation;
  readonly audit?: AuditStatus;
}
