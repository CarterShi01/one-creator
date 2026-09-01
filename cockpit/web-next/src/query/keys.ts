export const queryKeys = {
  probe: {
    all: ["deployment-probe"] as const,
    health: () => ["deployment-probe", "health"] as const,
    principal: () => ["deployment-probe", "principal"] as const,
  },
  space: {
    all: ["space"] as const,
    page: () => ["space", "page"] as const,
    resource: (kind: "goal" | "project", id: string) => ["space", "resource", kind, id] as const,
    tasks: (project: string) => ["space", "project", project, "tasks"] as const,
    execution: (project: string, taskId: string) => ["space", "project", project, "task", taskId, "execution"] as const,
    candidates: (project: string, taskId: string) => ["space", "project", project, "task", taskId, "candidates"] as const,
    memory: (ref: string) => ["space", "memory", ref] as const,
    intent: (ref: string) => ["space", "intent", ref] as const,
  },
  today: {
    all: ["today"] as const,
    overview: () => ["today", "overview"] as const,
    triage: () => ["today", "triage"] as const,
  },
};
