import type { Intent } from "../../contract/intent.js";
import type { ApprovalArgs } from "./approval.js";
import { withApproval } from "./approval.js";

export interface IntentToolCall {
  tool: "memory_write" | "project_upsert" | "team_upsert" | "goal_upsert" | "area_upsert";
  args: Record<string, unknown>;
}

/**
 * JSON omits `undefined`, while the intent validator deliberately represents
 * absent optional fields as `null`.  Neither may become part of a tool
 * command: the Python boundary receives omitted optional arguments as its own
 * defaults and canonicalises them away before consuming an approval binding.
 *
 * Keeping that wire rule here means the command passed to
 * `approval_binding_prepare` and the command that reaches the mutation are
 * byte-for-byte the same semantic object.  Do not use a truthiness filter:
 * empty arrays are meaningful (for example, clearing a project's goals).
 */
function wireArgs(values: Record<string, unknown>): Record<string, unknown> {
  return Object.fromEntries(Object.entries(values).filter(([, value]) => value != null));
}

/**
 * Translates the intent wire contract into an existing brain MCP tool
 * signature. This layer only translates parameters, never executes or
 * persists anything — the private-side tool and applier remain the authority.
 */
export function intentToolCall(intent: Intent, approval?: ApprovalArgs): IntentToolCall {
  switch (intent.target) {
    case "memory":
      return withApproval({
        tool: "memory_write",
        args: wireArgs({
          content: intent.content,
          project: intent.slug,
          scope: "project",
          title: intent.title,
        }),
      }, approval);
    case "project":
      return withApproval({
        tool: "project_upsert",
        args: wireArgs({
          slug: intent.slug,
          description: intent.content,
          title: intent.title,
          category: intent.category,
          division: intent.division,
          area: intent.area,
          goals: intent.goals,
        }),
      }, approval);
    case "team":
      return withApproval({
        tool: "team_upsert",
        args: wireArgs({ scope: intent.scope, name: intent.slug, body: intent.content }),
      }, approval);
    case "goal":
      return withApproval({
        tool: "goal_upsert",
        args: wireArgs({
          slug: intent.slug,
          why: intent.content,
          area: intent.area,
          title: intent.title,
          horizon: intent.horizon,
          success: intent.success,
        }),
      }, approval);
    case "area":
      return withApproval({
        tool: "area_upsert",
        args: wireArgs({
          slug: intent.slug,
          why: intent.content,
          title: intent.title,
          standard: intent.standard,
          objects: intent.objects,
        }),
      }, approval);
  }
}
