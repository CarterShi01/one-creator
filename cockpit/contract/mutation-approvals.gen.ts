// Generated — do not hand-edit. Produced by `tools/gen-cockpit-artifacts.py` from brain's own source of truth.
// Editing this file does not change brain's behavior, it only makes the next `--check` report drift.
//
// The closed set of mutation tools requiring a durable approval triplet,
// derived from Brain SurfaceRegistry's own approval field.
// The panel only passes the triplet returned by approval_prepare through
// to these tools; whether a call is actually allowed is still decided by
// brain MCP's own persona/surface and mutation_contract.

export const EXPLICIT_CONFIRMATION_TOOLS = [
] as const;

export type ExplicitConfirmationTool = (typeof EXPLICIT_CONFIRMATION_TOOLS)[number];
export const MUTATION_APPROVALS_REVISION = "sha256:4f53cda18c2baa0c0354bb5f9a3ecbe5ed12ab4d8e11ba873c2f11161202b945";
