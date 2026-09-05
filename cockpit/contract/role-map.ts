export interface RoleMapSource {
  key: string;
  owner: string;
  classification: string;
  source: string;
}

export interface RoleMapMember {
  ref: string;
  name: string;
  kind: "skill" | "tool";
  description: string;
  /** Skill's complete model-executed procedure. It is intentionally absent
   * from Tool cards, whose executable contract is `input_schema`. */
  instructions?: string;
  /** The exact Contexture wire schema accepted by a runtime Tool. */
  input_schema?: Record<string, unknown>;
  uses: string[];
  read_only?: boolean;
  sources?: RoleMapSource[];
}

export interface RoleMapRole {
  ref: string;
  name: string;
  description: string;
  instructions: string;
  uses: string[];
  sources: RoleMapSource[];
  roles: RoleMapRole[];
  skills: RoleMapMember[];
  tools: RoleMapMember[];
}

export interface McpRoleSurface {
  id: "runtime" | "architecture";
  label: string;
  server_ref: string;
  endpoint: string;
  execution: "runtime" | "disclosure-only";
  gateway_tools: string[];
  prompts: string[];
  counts: { role: number; skill: number; tool: number };
  roots: RoleMapRole[];
}

export interface McpRoleMap {
  schema: "oc.mcp-role-map/1";
  content_digest: string;
  surfaces: McpRoleSurface[];
}
