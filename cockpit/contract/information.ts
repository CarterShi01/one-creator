export type InformationStage = "received" | "enriched" | "triaged" | "actioned" | "delivered" | "archived" | "failed";
export type InformationPriority = "p0" | "p1" | "p2" | "p3";

export interface InformationEvent {
  readonly schema: "oc.information-event/1";
  readonly event_id: string;
  readonly source: string;
  readonly source_event_id: string;
  readonly kind: string;
  readonly stage: InformationStage;
  readonly priority: InformationPriority;
  readonly occurred_at: string;
  readonly received_at: string;
  readonly updated_at: string;
  readonly thread_ref?: string;
  readonly payload: Readonly<Record<string, unknown>>;
  readonly enrichment?: Readonly<Record<string, string>>;
  readonly triage?: {
    readonly decision: "reply" | "route" | "digest" | "archive" | "discard";
    readonly summary: string;
    readonly action_ref: string;
    readonly decided_by: "info-interaction-officer";
  };
  readonly delivery?: Readonly<Record<string, unknown>>;
  readonly history: readonly { readonly stage: InformationStage; readonly at: string }[];
}

export interface InformationOverview {
  readonly ok: true;
  readonly schema: "oc.information-overview/1";
  readonly observed_at: string;
  readonly owner: "information";
  readonly provider: "information-hermes";
  readonly officer: "info-interaction-officer";
  readonly stages: readonly InformationStage[];
  readonly counts: Readonly<Record<InformationStage, number>>;
  readonly events: readonly InformationEvent[];
  readonly processor: {
    readonly status: "configured" | "unavailable";
    readonly detail: string;
    readonly instance_id: "information";
    readonly role: "info-interaction-officer";
  };
  readonly source: { readonly ok: boolean; readonly state: string; readonly detail?: string };
}

export type InformationConnectionGroup = "inbound" | "agent" | "processing" | "outbound";
export type InformationConnectionState = "connected" | "available" | "declared" | "unavailable";

export interface InformationCapability {
  readonly id: string;
  readonly label: string;
  readonly description: string;
  readonly state: "available" | "unavailable";
  readonly source_ref: string;
}

export interface InformationConnection {
  readonly id: string;
  readonly label: string;
  readonly group: InformationConnectionGroup;
  readonly kind: "connector" | "tool-plane" | "tool-bundle";
  readonly provider: string;
  readonly description: string;
  readonly state: InformationConnectionState;
  readonly source_ref: string;
  readonly evidence: string;
}

export interface InformationConnections {
  readonly ok: true;
  readonly schema: "oc.information-connections/1";
  readonly observed_at: string;
  readonly owner: "information";
  readonly provider: "information-hermes";
  readonly officer: "info-interaction-officer";
  readonly processor: InformationOverview["processor"] & {
    readonly runtime_state: "connected" | "unavailable";
    readonly runtime_error?: string;
  };
  readonly capabilities: readonly InformationCapability[];
  readonly connections: readonly InformationConnection[];
}
