import type { Intent } from "../../contract/intent.js";

export interface IntentToolCall {
  tool: "memory_write" | "project_upsert" | "team_upsert" | "goal_upsert" | "area_upsert";
  args: Record<string, unknown>;
}

/**
 * Intent wire contract → 既有 brain-mcp 工具签名。
 * 这里只翻译参数,不执行、不持久化;私域工具与 applier 仍是权威。
 */
export function intentToolCall(intent: Intent): IntentToolCall {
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
      return {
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
      };
    case "team":
      return {
        tool: "team_upsert",
        args: { scope: intent.scope, name: intent.slug, body: intent.content },
      };
    case "goal":
      return {
        tool: "goal_upsert",
        args: {
          slug: intent.slug,
          why: intent.content,
          area: intent.area,
          title: intent.title,
          horizon: intent.horizon,
          success: intent.success,
        },
      };
    case "area":
      return {
        tool: "area_upsert",
        args: {
          slug: intent.slug,
          why: intent.content,
          title: intent.title,
          standard: intent.standard,
          objects: intent.objects,
        },
      };
  }
}
