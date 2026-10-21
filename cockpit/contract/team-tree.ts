import type { McpRoleSurface } from "./role-map.js";

/** One browser-facing Team hierarchy snapshot. Role is the only tree node;
 * execution metadata is joined by the server, never by display code. */
export interface TeamTreeProfile {
  readonly name: string;
  readonly division: string;
  readonly hand: string;
  readonly project?: string;
  readonly is_orchestrator: boolean;
  readonly description: string;
  readonly assignable: boolean;
}

export interface TeamTreeSnapshot {
  readonly schema: "oc.team-tree/1";
  readonly content_digest: string;
  readonly surfaces: readonly McpRoleSurface[];
  readonly roster: readonly TeamTreeProfile[];
}
