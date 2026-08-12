import type { Intent } from "../../contract/intent.js";
import type { ApprovalArgs } from "./approval.js";
import { withApproval } from "./approval.js";

export interface IntentToolCall {
  tool: "memory_write" | "project_upsert" | "team_upsert" | "goal_upsert" | "area_upsert";
  args: Record<string, unknown>;
}

/**
 * Translates the intent wire contract into an existing brain MCP tool
 * signature. This layer only translates parameters, never executes or
 * persists anything — the private-side tool and applier remain the authority.
 */
export function intentToolCall(intent: Intent, approval?: ApprovalArgs): IntentToolCall {
  switch (intent.target) {
    case "memory":
      return {
        tool: "memory_write",
        args: {
          content: intent.content,
          project: intent.slug,
          scope: "project",
          title: intent.title,
        },
      };
    case "project":
      return withApproval({
        tool: "project_upsert",
        args: {
          slug: intent.slug,
          description: intent.content,
          title: intent.title,
          category: intent.category,
          division: intent.division,
          area: intent.area,
          goals: intent.goals,
        },
      }, approval);
    case "team":
      return withApproval({
        tool: "team_upsert",
        args: { scope: intent.scope, name: intent.slug, body: intent.content },
      }, approval);
    case "goal":
      return withApproval({
        tool: "goal_upsert",
        args: {
          slug: intent.slug,
          why: intent.content,
          area: intent.area,
          title: intent.title,
          horizon: intent.horizon,
          success: intent.success,
        },
      }, approval);
    case "area":
      return withApproval({
        tool: "area_upsert",
        args: {
          slug: intent.slug,
          why: intent.content,
          title: intent.title,
          standard: intent.standard,
          objects: intent.objects,
        },
      }, approval);
  }
}
