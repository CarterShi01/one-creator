// Generated — do not hand-edit. Produced by `tools/gen-cockpit-artifacts.py` from brain's own source of truth.
// Editing this file does not change brain's behavior, it only makes the next `--check` report drift.
//
// The closed set of mutation tools requiring a durable approval triplet,
// derived from the domain-capabilities catalog's own approval field.
// The panel only passes the triplet returned by approval_prepare through
// to these tools; whether a call is actually allowed is still decided by
// brain MCP's own persona/surface and mutation_contract.

export const EXPLICIT_CONFIRMATION_TOOLS = [
  "area_upsert",
  "focus_update",
  "goal_context_update",
  "goal_upsert",
  "memory_ingest_adr",
  "memory_write",
  "project_archive",
  "project_context_update",
  "project_intent_accept",
  "project_intent_archive",
  "project_intent_create",
  "project_intent_link",
  "project_intent_patch",
  "project_intent_reject",
  "project_intent_set_links",
  "project_intent_supersede",
  "project_pause",
  "project_resume",
  "project_upsert",
  "resource_upsert",
  "role_upsert",
  "team_upsert",
  "workitem_abandon",
  "workitem_accept",
  "workitem_cancel",
  "workitem_create",
  "workitem_update",
] as const;

export type ExplicitConfirmationTool = (typeof EXPLICIT_CONFIRMATION_TOOLS)[number];
export const MUTATION_APPROVALS_REVISION = "sha256:072fde50d387af347d8747462c006079601f64362b68cce17ea7a703b964589d";
