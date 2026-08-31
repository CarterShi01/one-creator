/** Owner landing positions for the closed set of observed page sources. */
export function sourceOwnerRoute(source: string): Record<string, string> | null {
  if (source === "projects" || source === "kanban" || source === "tasks" || source === "project_intents") {
    return { v: "map", kind: "projects" };
  }
  if (source === "areas" || source === "goals" || source === "focus") {
    return { v: "map", kind: "goals" };
  }
  if (source === "team" || source === "team_resources") {
    return { v: "map", kind: "team" };
  }
  if (source === "team_drafts") {
    return { v: "map", kind: "team", lens: "review" };
  }
  if (source === "team_ops") {
    return { v: "map", kind: "team", lens: "run" };
  }
  if (source === "infra" || source === "health") {
    return { v: "map", kind: "infra" };
  }
  if (source === "cron") {
    return { v: "assistant", assistant: "automation" };
  }
  if (source === "notebook") {
    return { v: "memory", knowledge: "notebook" };
  }
  if (source === "memory") {
    return { v: "memory", knowledge: "memory" };
  }
  if (source === "desk") {
    return { v: "onboarding", system: "files" };
  }
  if (source === "storage") {
    return { v: "onboarding", system: "health", source: "storage" };
  }
  return null;
}
