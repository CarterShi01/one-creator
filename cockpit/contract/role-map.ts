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
