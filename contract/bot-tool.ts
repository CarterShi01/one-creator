import type {
  SemanticAudience,
  SemanticDomain,
  SemanticExposure,
} from "./semantic.js";

export type BotToolEffect = "read" | "navigate" | "write" | "execute";
export type BotToolAuthorization = "utterance" | "preview" | "authority";
export type BotToolExecutor =
  | { kind: "web"; binding: string }
  | { kind: "brain-mcp"; tool: string }
  | { kind: "composite"; binding: string; tools: string[] };

export interface ToolSemantic {
  domain: SemanticDomain;
  aliases: string[];
  tags: string[];
  exposure: SemanticExposure;
  source_refs: string[];
}

export interface ToolDescriptor {
  schema_version: 1;
  id: string;
  title: string;
  description: string;
  inputSchema: Record<string, unknown>;
  effect: BotToolEffect;
  authorization: BotToolAuthorization;
  executor: BotToolExecutor;
  audiences: SemanticAudience[];
  surfaces: string[];
  implementation_status: "implemented" | "verified";
  deployment_status: "not_deployed" | "partial" | "deployed" | "unknown";
  semantic: ToolSemantic;
}

export interface BotToolCall {
  call_id: string;
  id: string;
  arguments: Record<string, unknown>;
}

export type BotToolResult =
  | {
      call_id: string;
      state: "succeeded";
      content?: unknown;
      refs?: string[];
      observation?: string;
      receipt?: unknown;
    }
  | {
      call_id: string;
      state: "failed" | "input-required" | "auth-required";
      error: string;
      detail?: string;
      /** Structured upstream rejection such as `{ok:false, stale:true}`; never treated as success. */
      content?: unknown;
    };
