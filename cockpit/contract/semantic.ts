export const SEMANTIC_KINDS = ["concept", "surface", "action", "trace"] as const;
export type SemanticKind = (typeof SEMANTIC_KINDS)[number];

export const SEMANTIC_DOMAINS = ["goal", "project", "task", "team", "infra", "cockpit", "memory", "context", "system"] as const;
export type SemanticDomain = (typeof SEMANTIC_DOMAINS)[number];

export type SemanticAudience = "founder" | "partner";
export type SemanticExposure = "public" | "scoped" | "private";
export type ImplementationStatus = "designed" | "implemented" | "verified" | "deprecated" | "unknown";
export type DeploymentStatus = "not_deployed" | "partial" | "deployed" | "unknown";

export interface SemanticCard {
  schema_version: 1;
  id: string;
  kind: SemanticKind;
  title: string;
  summary: string;
  domain: SemanticDomain;
  aliases?: string[];
  tags?: string[];
  implementation_status: ImplementationStatus;
  deployment_status: DeploymentStatus;
  audiences: SemanticAudience[];
  exposure: SemanticExposure;
  source_refs: string[];
  relations?: Record<string, string[]>;
  last_reconciled: string;
  meaning?: string;
  not?: string[];
  purpose?: string;
  route?: string;
  objects?: string[];
  actions?: string[];
  effect?: "explain" | "navigate" | "read" | "draft" | "write" | "execute";
  intent_examples?: string[];
  source_repo?: "one-creator" | "oc-cockpit";
}

export interface SemanticRef {
  id: string;
  kind: SemanticKind;
  title: string;
  summary: string;
  implementation_status: ImplementationStatus;
  deployment_status: DeploymentStatus;
  source_refs: string[];
}

export interface SemanticBundle {
  catalog_revision: string;
  refs: SemanticRef[];
  prompt: string;
  unavailable?: boolean;
}

export interface LlmUsage {
  calls: number;
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
  source: "provider" | "estimated" | "mixed";
}
