export type ExternalToolState =
  | "declared" | "warming" | "ready" | "degraded" | "unavailable" | "contract-drift";

export interface ExternalToolStatus {
  readonly binding_id: string;
  readonly target: string;
  readonly route: string;
  readonly role_ref: string;
  readonly state: ExternalToolState;
  readonly declared_tool_count: number;
  readonly contract_digest: string;
  readonly observed_tool_count: number | null;
  readonly observed_digest: string | null;
  readonly last_initialized: string | null;
  readonly last_success: string | null;
  readonly last_failure: string | null;
  readonly error: string | null;
  readonly next_retry: string | null;
  readonly deployed_unit_ref: string;
}

export interface ExternalToolsPage {
  readonly schema: "oc.external-tools/1";
  readonly observed_at: string;
  readonly source: { readonly ok: boolean; readonly state: string };
  readonly count: number;
  readonly external_tools: readonly ExternalToolStatus[];
}
